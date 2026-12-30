float gleam(vec3 n,vec3 h,float q){
  return pow(max(0.,dot(n,normalize(h))),q);
}
vec3 srgb2lin(vec3 c){
  return pow(max(c,vec3(0.)),vec3(2.2));
}
vec3 lin2srgb(vec3 c){
  return pow(max(c,vec3(0.)),vec3(1./2.2));
}
vec3 studio(vec3 albedo,vec3 normal,vec3 baked,float kind,float gold,vec2 uv,float lightMode,float fabricSheen,float fabricRough){
  vec3 n=normalize(normal);
  if(n.z<0.)n=-n;
  vec3 alb=srgb2lin(albedo);
  vec3 ao=srgb2lin(baked);
  float aoScalar=clamp(dot(ao,vec3(.3333)),.45,1.);
  // Only apply metallic zari response to explicit metallic regions (gold > 0), never green-channel heuristics.
  float zari=clamp(gold,0.,1.);

  // Mode 0: Original Colour — neutral D65 reference lighting, zero tinting or contrast distortion.
  if(lightMode<.5&&kind==1.){
    vec3 key=normalize(vec3(-.35,.55,.88));
    float ndl=max(0.,dot(n,key));
    float fold=sin(uv.x*38.+uv.y*4.5)*.5+sin(uv.x*17.-uv.y*11.)*.5;
    float crease=smoothstep(.35,.95,abs(fold));
    float neutral=.74+.26*ndl;
    neutral*=1.-.035*crease;
    neutral*=mix(.88,1.,aoScalar);
    vec3 outLin=alb*neutral;
    return lin2srgb(clamp(outLin,0.,1.));
  }

  vec3 key=normalize(vec3(-.86,.72,.86));
  vec3 fill=normalize(vec3(.91,.32,.25));
  vec3 back=normalize(vec3(.68,.71,-.56));
  if(lightMode>=1.5){
    // Mode 2: Outdoor Lighting — crisp D65 sun key + cool sky fill.
    key=normalize(vec3(-.55,.85,.72));
    fill=normalize(vec3(.75,.55,.35));
  }
  float d=dot(n,key),f=dot(n,fill);
  float rim=pow(1.-abs(n.z),2.85)*(.54+.46*n.y);
  float edge=pow(max(0.,dot(n,back)),2.25);

  vec3 keyCol=lightMode>=1.5?vec3(1.,.99,.96):vec3(.98,.96,.94);
  vec3 fillCol=lightMode>=1.5?vec3(.24,.28,.34):vec3(.20,.21,.24);
  vec3 ambCol=lightMode>=1.5?vec3(.42,.45,.49):vec3(.40,.40,.41);
  vec3 diffuse=ambCol+.05*n.y+keyCol*max(0.,d)*.62+fillCol*max(0.,f)+vec3(edge*.22);
  vec3 warm=vec3(1.,.86,.68),ice=vec3(.98,.98,1.);
  float a=gleam(n,vec3(-.425,.302,1.),32.);
  float b=gleam(n,vec3(.87,.171,.66),56.);
  vec3 glint=ice*(a+.65*b)*.045;
  vec3 tint=mix(vec3(1.),ao,.35);

  if(kind==1.){
    vec3 h=normalize(vec3(n.x,n.y*.53,n.z));
    float band=gleam(h,vec3(-.495,.107,1.),37.);
    float strip=gleam(h,vec3(.891,.02,.67),21.);
    float soft=gleam(h,vec3(-.3,.18,1.),8.);
    float sheen=(.09*band+.05*strip+.035*soft+.06*rim+.07*edge)*fabricSheen*(1.15-.55*fabricRough);
    glint=mix(ice,alb,.35)*sheen;
    vec2 threads=uv*vec2(378.,820.);
    vec2 atten=vec2(1.)-smoothstep(vec2(.08),vec2(.58),fwidth(threads));
    float weave=dot(atten,sin(threads*6.2831853));
    diffuse+=vec3(weave*(.015+.035*zari));
    float fold=sin(uv.x*38.+uv.y*4.5)*.5+sin(uv.x*17.-uv.y*11.)*.5;
    float crease=smoothstep(.35,.95,abs(fold));
    diffuse*=1.-.05*crease;
    glint*=1.-.18*crease;
  }
  if(kind==2.){
    float strand=sin(uv.x*760.+sin(uv.y*16.)*3.5+uv.y*48.);
    float fine=sin(uv.x*1420.+uv.y*96.)*.5;
    glint=ice*(a*.055+b*.095+edge*.16+rim*.045)*(.84+.16*(strand+fine)*.67);
    diffuse*=.84+.12*strand;
  }
  if(kind==3.){
    // Subsurface-scattering wrap lighting + subtle micro-roughness for softer natural skin in Modes 1/2.
    float ndl=dot(n,key);
    float wrap=max(0.,(ndl+.52)/1.52);
    float sss=smoothstep(-.30,.38,ndl)*(1.-smoothstep(.15,.78,ndl));
    float pore=sin(uv.x*620.)*cos(uv.y*620.)*.012;
    vec3 scatter=vec3(.96,.48,.34)*sss*.16;
    diffuse=vec3(.41,.38,.38)+vec3(.52,.49,.47)*wrap+scatter+vec3(.14,.14,.16)*max(0.,f)+.04*n.y+edge*.14+pore;
    glint=ice*(.022*a+.014*b)+warm*(.05*edge+.025*rim);
    tint=pow(ao,vec3(.49,.535,.536));
  }
  if(kind==4.){
    // Crisp cornea highlight + natural iris depth.
    float cornea=gleam(n,vec3(-.28,.32,1.),190.);
    glint=ice*(.26*cornea+.12*gleam(n,vec3(-.24,.24,1.),96.)+.06*b);
    diffuse=.58+.42*diffuse;
    tint=pow(ao,vec3(.345));
  }
  if(zari>0.){
    float hot=gleam(n,vec3(-.701,.155,1.),126.)+gleam(n,vec3(.4,.015,.97),99.);
    diffuse=mix(diffuse,diffuse*.85+warm*(.18+.14*n.y),zari);
    glint+=zari*mix(warm,ice,.71)*(.415*hot+.172*a+.247*b+.084*edge);
  }
  vec3 res=(alb*diffuse+glint+vec3(.04*rim+.05*edge))*tint;
  return lin2srgb(clamp(res,0.,1.));
}