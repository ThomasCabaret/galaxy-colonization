#version 330
uniform sampler3D volume;
uniform vec2 resolution;
uniform vec3 eye;
uniform vec3 target;
uniform vec3 box_size;
uniform int mode;
uniform float exposure;
uniform float density_norm;
uniform float slice_limit;
in vec2 uv;
out vec4 frag;

void main() {
    vec2 p = (2.0*gl_FragCoord.xy-resolution)/resolution.y;
    vec3 forward = normalize(target-eye);
    vec3 right = normalize(cross(forward, vec3(0,0,1)));
    vec3 up = cross(right, forward);
    vec3 ray = normalize(forward*1.8 + p.x*right + p.y*up);
    vec3 inv = 1.0/ray;
    vec3 t0 = (-box_size-eye)*inv;
    vec3 t1 = (box_size-eye)*inv;
    vec3 near3 = min(t0,t1), far3=max(t0,t1);
    float start = max(0.0,max(near3.x,max(near3.y,near3.z)));
    float stop = min(far3.x,min(far3.y,far3.z));
    vec3 background = vec3(0.018,0.027,0.046);
    vec3 sum = vec3(0);
    float alpha = 0.0;
    float stepSize = max(0.0001,(stop-start)/280.0);
    for (int i=0; i<280; i++) {
        if (stop<=start || alpha>0.985) break;
        vec3 pos = eye + ray*(start+(float(i)+0.5)*stepSize);
        vec3 coord = pos/(2.0*box_size)+0.5;
        if (coord.z>slice_limit) continue;
        vec4 s = texture(volume,coord);
        float density = max(0.0,(exp(s.r)-1.0)/density_norm);
        float d = pow(density,0.65);
        vec3 color = mix(vec3(0.19,0.25,0.34),vec3(0.74,0.68,0.55),min(1.0,d/5.0));
        if (mode==0) {
            float active=clamp(s.g,0,1);
            float abandoned=max(0.0,s.a-active);
            // Symmetric categorical colours: abandoned regions cannot be
            // overwritten by green merely because some activity remains.
            vec3 visited = active>=abandoned ? vec3(0.10,1.0,0.48) : vec3(1.0,0.10,0.62);
            color=mix(vec3(0.19,0.32,0.53),visited,pow(clamp(s.a,0,1),0.25));
            // Keep the unvisited foreground transparent enough to inspect
            // an interior front in a resolved local 3D window.
            d *= 0.025 + 0.975*sqrt(clamp(s.a,0,1));
        } else if (mode==1) {
            color=mix(vec3(0.92,0.28,0.15),vec3(0.22,0.76,0.98),s.b);
        } else if (mode==2) {
            color=mix(vec3(0.20,0.28,0.40),vec3(0.98,0.69,0.32),pow(s.a,0.3));
        }
        float opacity=1.0-exp(-d*stepSize*exposure*18.0);
        sum+=(1.0-alpha)*opacity*color;
        alpha+=(1.0-alpha)*opacity;
    }
    vec3 result=sum+(1-alpha)*background;
    result=pow(result,vec3(0.76));
    frag=vec4(result,1);
}
