#include "Assets.h"
#include <turbojpeg.h>
#include <memory>
#include <stdexcept>

namespace blue {
// The codec writes straight into the same texture storage as PNG, BMP and TGA.
Image decodeJpeg(const std::vector<std::uint8_t>& bytes, unsigned limit) {
    std::unique_ptr<void, decltype(&tjDestroy)> decoder(tjInitDecompress(), &tjDestroy);
    if (!decoder) throw std::runtime_error("Cannot initialize JPEG decoder");
    int w = 0, h = 0, subsampling = 0, colorSpace = 0;
    if (tjDecompressHeader3(decoder.get(), bytes.data(), bytes.size(), &w, &h, &subsampling, &colorSpace) != 0)
        throw std::runtime_error(tjGetErrorStr2(decoder.get()));
    Image image;
    image.allocate(w, h, limit);
    if (tjDecompress2(decoder.get(), bytes.data(), bytes.size(), image.rgba.data(),
                      w, 0, h, TJPF_RGBA, TJFLAG_STOPONWARNING) != 0)
        throw std::runtime_error(tjGetErrorStr2(decoder.get()));
    return image;
}
// Encode straight RGBA as RGB JPEG; alpha does not exist in JPEG.
Bytes encodeJpeg(const Image& image, int quality) {
    if(quality<1 || quality>100 || image.width<=0 || image.height<=0 ||
       std::uint64_t(image.width)*image.height>8192ull*8192ull ||
       image.rgba.size()!=std::size_t(image.width)*image.height*4)
        throw std::invalid_argument("TRE invalid JPEG dimensions or quality.");
    std::unique_ptr<void, decltype(&tjDestroy)> encoder(tjInitCompress(), &tjDestroy);
    if(!encoder)throw std::runtime_error("Cannot initialize JPEG encoder");
    unsigned char* data=nullptr;
    unsigned long size=0;
    int result=tjCompress2(encoder.get(),image.rgba.data(),image.width,0,image.height,
                           TJPF_RGBA,&data,&size,TJSAMP_444,quality,0);
    std::unique_ptr<unsigned char,decltype(&tjFree)> output(data,&tjFree);
    if(result!=0 || !data || !size)throw std::runtime_error(tjGetErrorStr2(encoder.get()));
    return Bytes(data,data+size);
}
} // namespace blue
