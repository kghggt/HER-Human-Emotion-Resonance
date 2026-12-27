#include <flutter/runtime_effect.glsl>
uniform vec2 bounds;
uniform float time;
uniform float voice;
uniform float focus;
uniform float tone;
out vec4 fragColor;
mat2 rot(float a){float s=sin(a),c=cos(a);return mat2(c,s,-s,c);}
float grain(vec2 p){vec3 v=fract(p.xyx*vec3(.1031,.1030,.0973));v+=dot(v,v.yzx+33.33);return fract((v.x+v.y)*v.z);}
float lattice(vec2 p){
 vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);
 return mix(mix(grain(i),grain(i+vec2(1,0)),f.x),mix(grain(i+vec2(0,1)),grain(i+vec2(1,1)),f.x),f.y);
}
float fb(vec2 p){
 float f=.0, a=.54;
 for(int i=0;i<4;i++){f+=a*lattice(p);p=mat2(1.66,1.14,-1.14,1.66)*p+2.3;a*=.485;}
 return f;
}
vec3 palette(float h){
 vec3 a=vec3(.28,.027,.105),b=vec3(.91,.185,.205),c=vec3(1.,.54,.295),d=vec3(1.,.90,.68);
 if(tone>.5){a=vec3(.078,.034,.26);b=vec3(.33,.24,.87);c=vec3(.69,.55,1.);d=vec3(.81,.976,1.);}
 if(tone>1.5){a=vec3(.0,.125,.185);b=vec3(.018,.53,.61);c=vec3(.25,.862,.795);d=vec3(.906,1.,.81);}
 vec3 col=mix(a,b,smoothstep(.0,.47,h));
 col=mix(col,c,smoothstep(.36,.77,h));
 col=mix(col,d,smoothstep(.65,1.05,h));
 return mix(col,vec3(1.),smoothstep(1.,1.6,h)*.88);
}
void main(){
 vec2 uv=FlutterFragCoord().xy / bounds;
 uv.y=1.-uv.y;
 float t=time*.3;
 vec2 q=(uv-.5)*3.13;
 float a=atan(q.y,q.x);
 float motion=.009+.025*voice;
 float radius=.995+.021*sin(t*3.5)+.041*voice-.052*focus
            +motion*(sin(a*3.+1.7*t)+.67*sin(4.*a-1.5*t)+.43*sin(a*7.+2.3*t));
 float r=length(q)/radius;
 float halo=.32*exp(-abs(r-1.)*6.)+.21*exp(-abs(r-1.)*35.);
 if(r>1.005){float opacity=halo*(1.-smoothstep(1.27,1.50,r));fragColor=vec4(palette(.54)*opacity,opacity);return;}
 float z=sqrt(max(0.,1.-r*r));
 vec2 p=q/radius;
 vec2 v=rot(-.47+sin(t*.88)*.19+focus*.7)*p;
 vec2 projected=v/(.74+.24*z);
 vec2 co=rot(.58*projected.y-.21*projected.x+.26*sin(t*.8))*projected;
 float f=fb(co*1.82+vec2(t*.63,z*.46-t*.36));
 float g=fb(co*2.55+vec2(f*1.45-t*.43,f*.76+t*.43));
 float drift=(f-.5)*.53+(g-.5)*.25;
 float light=.39+.25*v.y-.21*v.x+.38*(g-.5)+.19*(f-.5);
 float layer=0.;
 for(int i=0;i<4;i++){
    float k=float(i);
    float speed=.66+.15*k;
    float band=projected.y+drift*(.7+k*.3)+.35*sin(projected.x*2.2+speed*t+k*.6)
             +.18*sin(projected.x*3.8-t*.68+k*.45)+.14*k-.20;
    float d=abs(band);
    float threads=sin(band*97.+g*7.+k+t)*.5+.5;
    float filaments=pow(threads,8.)*exp(-5.*d);
    layer+=(.29*exp(-d*8.)+.18*exp(-d*51.)+.07*filaments)*(.94-.13*k);
 }
 float edge=1.-z;
 float rim=pow(edge,1.7)*(.56+.17*sin(a*4.+t*1.2))+.16*exp(-abs(1.-r)*120.);
 float mist=fb(vec2(4.*co.x,4.*co.y)+vec2(drift*3.-t*.2,t*.32));
 float core=exp(-2.5*dot(v-vec2(-.2,.19),v-vec2(-.2,.19)));
 float l=light+layer*.79+rim+.17*core+.265*(mist-.5)+voice*.12;
 l+=.15*cos(14.*z+13.*drift+t)*smoothstep(.65,1.,r);
 vec3 col=palette(l);
 col+=(grain(FlutterFragCoord().xy)-.5)*.054;
 float coverage=smoothstep(.998,1.005,r);
 float alpha=mix(1.,halo,coverage);
 fragColor=vec4(mix(col,palette(.54),coverage)*alpha,alpha);
}
