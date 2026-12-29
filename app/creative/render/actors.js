// Local puppet library. Joint positions use the desk as a fixed reference.
const ramp=(t,a,b)=>Math.max(0,Math.min(1,(t-a)/(b-a)))
const ease=(t,a,b)=>{const u=ramp(t,a,b);return u*u*(3-2*u)}
const mix=(a,b,u)=>a+(b-a)*u
function sandwich(x,y,s,a,t,pen=false,glasses=0){
 group(x,y,s,a,()=>{
  for(const d of [-1,1])group(d*101,127,d,0,()=>{
   line('M0 0 Q28 83 11 133',K,18);oval(37,130,52,22,K,-.22)
  },1)
  shape('M-244 61 Q-305 206 -159 201 H167 Q303 197 236 61',O,K,8)
  shape('M-244 42 Q-314 148 -161 150 H161 Q310 139 244 42',B,K,8)
  shape('M-243 40 L-103 119 -20 81 110 139 248 38 V3 H-244Z',Y,K,7)
  rect(-255,-34,510,111,R,52)
  for(let i=0;i<8;i++)oval(-232+66*i,5,50,37,i%2?M:T)
  shape('M-244 12 Q-309 -8 -273 -79 Q-341 -211 -204 -256 Q-77 -293 9 -266 Q207 -309 265 -197 Q311 -147 266 -78 Q292 -2 238 15 Q-4 39 -244 12',Y,K,8)
  shape('M-222 0 Q-268 -19 -244 -89 Q-297 -197 -181 -226 Q-77 -250 11 -235 Q205 -267 242 -180 Q273 -130 228 -86 Q248 -12 208 0Z','#ffe4a3')
  for(let i=0;i<17;i++)oval(209*cos(i*4.4),-127+79*sin(i*1.72),5+i%4,5,Y)
  for(const d of [-1,1]){
   oval(d*133,-67,36,21,P)
   if(t%2.46<.13)line('M'+(d*82-20)+' -108 h40',K,10)
   else oval(d*82,-108,16,34,K)
   line('M'+(d*82-27)+' -168 q24 -16 53 -2',K,10)
  }
  line(glasses>.4?'M-41 -64 Q-6 -19 47 -65':'M-34 -43 Q-6 -61 36 -46',K,9)
  if(glasses>0)shades(0,-330+213*glasses,2.1)
  if(pen){
   line('M-245 12 Q-375 -57 -311 -145',K,15)
   group(-309,-149,1,-.38+.06*sin(8*t),()=>{
    rect(-18,-192,36,336,G,14);rect(-20,-185,40,59,Y,5)
    shape('M-18 134 L0 212 18 134',K);rect(-20,97,40,15,Y)
   })
   oval(-309,-139,38,34,K)
  }else{
   line('M-236 9 Q-344 -59 -312 -146',K,17)
   oval(-312,-145,32,31,K)
  }
  const adjust=ease(t,12.09,12.49)-ease(t,12.67,12.96)
  group(236,8,1,.21*sin(10*t)-adjust*.82,()=>{
   line('M0 0 Q108 4 77 -137',K,15);oval(77,-137,34,32,K)
   line('M68 -137 l-22 -49 M85 -137 l9 -59',K,15)
  })
 })
}
function head(x,y,scale,tilt,t,second,grin,blink,glance){
 const skin=second?'#a95334':'#ffaf70',dark=second?'#853d2b':'#e37c54'
 group(x,y,scale,tilt,()=>{
  if(second){
   for(let j=0;j<12;j++)oval(125*cos(j*tau/12),-31+144*sin(j*tau/12),65,64,K)
  }else{
   oval(-25,-59,166,171,K)
   oval(-139,-134,77,78,K)
  }
  for(const d of [-1,1]){
   oval(143*d,41,38,44,skin);oval(150*d,43,17,21,dark)
   if(!second)ring(154*d,88,22,Y,9)
  }
  shape('M-143 -57 C-147 -213 142 -196 144 -48 L137 58 Q134 160 38 183 C-73 207 -132 139 -138 65Z',skin)
  if(second){
   for(let j=0;j<6;j++)oval(-118+j*45,-112-25*sin(j*.7),45,53,K)
   shape('M-126 76 Q-69 132 -37 100 Q0 80 37 100 Q92 124 132 66 Q111 186 14 190 Q-99 188 -126 76',K)
  }else{
   shape('M-155 14 Q-174 -187 -27 -183 Q112 -187 153 -96 Q156 -40 141 -13 Q97 -35 73 -109 Q31 -22 -117 -40 L-140 22Z',K)
   line('M-163 -114 Q-127 -211 18 -195',P,27)
   line('M-182 -48 Q-185 -92 -158 -135',B,6)
  }
  for(const d of [-1,1]){
   const cx=d*62
   const brow= -27-13*grin+(d===-1?-12*glance:6*glance)
   line('M'+(cx-24)+' '+brow+' q25 -14 48 0',K,9)
   oval(d*95,61,30,17,second?'#d97551':'#ff795f')
   if(blink)line('M'+(cx-17)+' 24 q17 -23 34 0',K,8)
   else{
    oval(cx,18,24,31,W);oval(cx+9*glance,21,12,22,K);oval(cx+9*glance+4,12,4,6,W)
   }
   if(second)ring(cx,17,48,L,7)
  }
  if(second)line('M-14 8 Q0 -3 14 8',L,7)
  line('M3 19 Q8 42 -8 53 Q-8 64 10 60',dark,7)
  group(0,second?107:100,1,0,()=>{
   if(grin<.3)line('M-24 0 Q0 '+(6+grin*52)+' 24 -3',K,8)
   else{
    group(0,0,.62+grin*.45,0,()=>{
     shape('M-56 -12 Q0 5 56 -12 Q47 46 0 42 Q-42 42 -56 -12',second?B:K)
     shape('M-50 -9 Q0 6 50 -9 L43 5 Q0 16 -43 5Z',W)
     shape('M-26 31 Q0 4 26 31 Q0 46 -26 31',P)
    })
   }
  })
 })
}
function employee(x,y,scale,t,second=false){
 const u=t-(second?1.408:0),dance=ease(u,8.35,9.12)
 const beat=(u-8.42)*tau*1.42, sway=sin(beat)*dance
 const bounce=(1-cos(beat*2))*dance, twist=sin(beat-.46)*dance
 const grin=second?ease(t,9.94,10.29):ease(u,6.65,7.15)-.93*ease(u,7.34,7.64)+.93*ease(u,8.13,8.57)
 const look=second?ease(t,10.01,10.21)-1:ease(u,7.22,7.39)-2*ease(u,7.64,7.82)+ease(u,8,8.2)
 const skin=second?'#a95334':'#ffaf70',cloth=second?L:R,shadow=second?'#93bc38':'#a41d24'
 group(x,y,scale,0,()=>{
  // The chair rotates less than the rib cage. The elbows follow opposite shoulders.
  group(12*twist,90,1,.03*twist,()=>rect(-260,-309,520,530,G,102))
  const sx=49*sway, sy=-229-24*bounce+15*sin(beat)*dance
  const shoulder=d=>[sx+d*174,sy+d*42*sway]
  const [lx,ly]=shoulder(-1),[rx,ry]=shoulder(1)
  shape('M-189 87 L'+lx+' '+ly+' Q'+sx+' '+(sy-157)+' '+rx+' '+ry+' L187 87Z',cloth)
  function arms(){for(const d of [-1,1]){
   const [ax,ay]=shoulder(d),ex=d*(214+29*sway*d),ey=-23-35*bounce
   line('M'+ax+' '+ay+' Q'+(d*248+sx)+' '+(ay+65)+' '+ex+' '+ey,cloth,130)
   line('M'+(ax-d*37)+' '+(ay+53)+' L'+(ex-d*62)+' '+ey,shadow,8)
   const bite=!second&&d===-1?1-ease(t,6.52,7.26):0
   let hx=mix(d*148+sx*.4,-125,bite),hy=mix(14-16*bounce-d*30*sway,-254,bite)
   line('M'+ex+' '+ey+' Q'+(ex+d*18)+' '+(hy+55)+' '+hx+' '+hy,skin,74)
   if(!second&&d===-1){
    const ang=mix(-.51,.92,bite)
    group(hx,hy,.74,ang,()=>{
     fork(0,-112,.96,0,K)
     if(t<6.52)tomato(0,-202,.56)
    })
   }
   oval(hx,hy,46,43,skin)
   line('M'+(hx-22)+' '+(hy-6)+' q23 -14 37 0',second?B:'#dc6946',5)
  }}
  group(sx,sy,1,.18*sway,()=>{
   rect(-53,-158,106,197,skin,50)
   shape('M-56 -46 L0 43 -93 20Z M56 -46 L0 43 93 20Z',C)
   for(let j=0;j<3;j++)oval(0,72+50*j,7,7,G)
  })
  head(sx+24*twist,sy-224-8*bounce,1,.105*twist+.04*look,t,second,grin,
    (t>6.48&&t<6.95)||(dance>.8&&cos(beat)>.48)||t>7.93&&t<8.04,look)
  arms()
 })
}
