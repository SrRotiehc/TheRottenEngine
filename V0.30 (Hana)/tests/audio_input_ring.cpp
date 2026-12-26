#include "../src/AudioInputRing.h"
#include <array>
#include <cassert>
#include <iostream>
using blue::audioInput::Ring;
int main(){
    Ring ring(4,2); // four complete samples, two bytes per PCM frame
    assert(ring.capacity()==4&&ring.available()==0&&ring.dropped()==0);
    const std::uint8_t in[]={1,2,3,4,5,6,7,8,9,10};
    ring.write(in,sizeof(in));
    assert(ring.available()==4&&ring.dropped()==1);
    std::array<std::uint8_t,8> out{};
    assert(ring.read(out.data(),2)==2);
    assert(out[0]==1&&out[1]==2&&out[2]==3&&out[3]==4);
    const std::uint8_t in2[]={11,12,13,14,15,16,99}; // last partial PCM frame ignored
    ring.write(in2,sizeof(in2));
    assert(ring.available()==4&&ring.dropped()==2);
    assert(ring.read(out.data(),4)==4);
    std::array<std::uint8_t,8> expected{5,6,7,8,11,12,13,14};
    assert(out==expected);
    assert(ring.read(out.data(),1)==0);
    ring.write(in,3);
    assert(ring.available()==1);
    ring.clear();
    assert(ring.available()==0&&ring.dropped()==0);
    bool rejected=false;
    try{Ring tooLarge(64*1024*1024,8);}catch(const std::invalid_argument&){rejected=true;}
    assert(rejected);
    std::cout<<"AUDIO_INPUT_RING_OK\n";
}
