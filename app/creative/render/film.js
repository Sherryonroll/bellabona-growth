function desktop(t){
 rect(0,0,1080,1920,P)
 for(let j=0;j<12;j++)rect(0,j*186,1080,3,'#ec8eab')
 group(55,160,.8,-.28,()=>{
  rect(-310,-340,480,529,G,30)
  for(let i=0;i<5;i++)for(let j=0;j<4;j++)rect(-209+j*93,-262+i*87,76,71,L,9)
 })
 group(998,327,1,.46,()=>{
  rect(0,-46,82,229,C,41);oval(0,0,151,151,C);oval(0,0,123,123,K)
  line('M-87 -12 Q-90 -59 -44 -78',B,11)
 })
 pencil(115,1421,1.52,-.65)
 for(let i=0;i<14;i++)oval(732+280*sin(i*3),1280+327*cos(i*4),10,6,O,i)
}
function notice(b,t){
 desktop(t)
 const pull=ease(t,1.55,2.38)
 // Keep the sender underneath the stationery until the signature beat.
 if(pull>0)sandwich(554,697+240*(1-pull),1.05*ease(t,1.55,1.99),-.049+.04*sin(t*5),t,true)
 const w=mix(1.14,.96,pull)
 group(540-1000*(1-ease(t,-.14,.58)),mix(880,1150,pull),w,mix(-.087,.047,pull),()=>{
  rect(-434,-324,894,696,K)
  rect(-448,-348,896,696,C)
  rect(-448,-348,896,13,G)
  type(words(b,'KÜNDIGUNG','NOTICE'),-354,-234,32,G,346,'left')
  type('12:00',348,-234,33,G,204,'right')
  rect(-380,-197,760,4,G)
  fit(b.hook,0,-62,758,232,G,138,'center',46)
  for(let j=0;j<2;j++)rect(-355,62+j*32,500-119*j,8,'#dfd2b7')
  if(pull>.02)group(-95,196,1,-.055,()=>{
   ctx.save();ctx.beginPath();ctx.rect(-280,-91,610*ease(t,1.88,2.6),149);ctx.clip()
   type(words(b,'Dein Pausenbrot.','Your sandwich.'),0,0,58,K,521)
   line('M-229 19 Q35 5 228 22',R,5);ctx.restore()
  })
 })
 const stamp=ease(t,3.21,3.52)
 if(stamp>0){
  group(832,1291,.86+1.6*(1-stamp),-.31,()=>{
   ctx.globalAlpha=stamp;oval(0,0,149,149,R);ring(0,0,134,C,5)
   type(words(b,'PAUSE','BREAK'),0,12,68,C,229,'center',.86)
   sparkle(0,-70,.34,C);sparkle(0,68,.34,C)
  })
 }
}
function invitation(b,t){
 rect(0,0,1080,1920,G)
 for(let j=0;j<24;j++)group(540,800,1,j*tau/24+.06*t,()=>{
  shape('M0 0 L-67 -1360 H67 Z','#075440')
 })
 const wear=ease(t,12.12,12.61)
 type('Bella&Bona',540,383,82,L,796,'center',.83)
 sandwich(540,774+12*sin(6*t),1.1,.06*sin(4*t),t,false,wear)
 sparkle(144,537,.89,L);sparkle(932,696,.72+sin(7*t)*.2,P)
 if(wear>.95)sparkle(690,634,.8*Math.max(0,1-(t-12.61)*2),C)
 const end=ease(t,12.69,13.21)
 group(0,105*(1-end),1,0,()=>{
  ctx.globalAlpha=end
  fit(offer(b),521,1089,810,94,C,77,'center')
  pill(b.cta,521,1227,G,P,673,123)
 })
 lunch(153,1700,.94,.06*t);lunch(896,1657,.99,-.12*t,1);lunch(531,1909,1.15,.42,2)
}

function film(b,t){
 const f=Math.round(t*30)
 if(f<117)notice(b,t)
 else if(f<144){
  const u=ease(t,3.9,4.35)
  rect(0,0,1080,1920,L)
  group(mix(832,540,u),mix(1291,952,u),.54+1.3*u,-.31+.46*u,()=>{
   lunch(0,0,1,.3);oval(0,0,243,243,R);ring(0,0,221,C,7)
   type(words(b,'PAUSE','BREAK'),0,20,104,C,385,'center',.86)
   sparkle(0,-110,.58,C);sparkle(0,111,.58,C)
  })
 }
 if(f>=131&&f<360){
  ctx.save()
  const cut=ease(f,130,144)
  if(f<144){
   oval(540,951,1200*cut+11,1200*cut+11,C)
   ctx.beginPath();ctx.arc(540,951,1200*cut,0,tau);ctx.clip()
  }
  if(f<201||b.food_only){
   const split=ease(f,157,172),y=1920-922*split
   photo(0,0,0,1080,y,1.04+.07*ease(f,131,201),.66,.29+.39*split)
   if(split){photo(5,0,y,1080,1030,1.09-.06*split,.55,.49);rect(0,y-6,1080,13,C)}
   if(f>=140)ribbon('Bella&Bona',540,360,382,C,G,-.04,55)
   if(f>=160)ribbon(f>279?words(b,'Alle essen zusammen.','Everyone eats together.'):words(b,'Jeder wählt selbst.','Everyone chooses.'),540,1000,863,G,P,-.044,69)
  }else if(f<223)photo(3,0,0,1080,1920,1.03+.08*ease(f,201,223),.63,.37)
  else if(f<247)photo(1,0,0,1080,1920,1.12-.07*ease(f,223,247),.53,.1)
  else if(f<273)photo(4,0,0,1080,1920,1.025+.075*ease(f,247,273),.37,.04)
  else if(f<298){
   photo(1,0,0,535,1920,1.04+.04*ease(f,273,298),.56,.14)
   photo(4,545,0,535,1920,1.04+.04*ease(f,273,298),.48,.03)
   rect(535,0,10,1920,P)
  }else{
   photo(2,0,0,1080,1920,1.05-.05*ease(f,298,355),.5,.51)
   if(f>=304)ribbon(words(b,'Alle essen zusammen.','Everyone eats together.'),540,1087,876,C,G,-.05,68)
  }
  ctx.restore()
 }else if(f>=360)invitation(b,t)
 if(f>=348&&f<=369)group(540,3160-4520*ease(f,348,369),1,-.105,()=>rect(-880,-1380,1760,2760,L))
}
