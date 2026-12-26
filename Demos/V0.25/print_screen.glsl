// A two-ink print. Set the dot spacing in pixels with camera.filterParams(5).
vec3 filterColor(vec3 color, vec2 coord) {
    float spacing = clamp(params.x, 3.0, 24.0);
    vec2 paper = coord * resolution / spacing;
    vec2 cell = fract(mat2(0.8, 0.6, -0.6, 0.8) * paper) - 0.5;
    float light = dot(color, vec3(0.2126, 0.7152, 0.0722));
    float radius = 0.64 * sqrt(1.0 - light);
    float ink = 1.0 - smoothstep(radius - 0.09, radius + 0.09, length(cell));
    vec3 pigment = mix(vec3(0.04, 0.09, 0.20), vec3(0.92, 0.19, 0.09),
                       smoothstep(0.0, 0.45, color.r - color.b));
    return mix(vec3(1.0, 0.94, 0.78), pigment, ink);
}
