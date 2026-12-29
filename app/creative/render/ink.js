// Original cut-paper drawing primitives. Coordinates are in final delivery pixels.
const G='#004836', P='#ffa6c8', L='#ddff90', C='#fffbe6', R='#d9271a', K='#26131c',
 Y='#ffbf2c', O='#ff6c30', T='#007650', B='#81312b', W='#fffef6', M='#a2d954'
const {sin,cos,PI}=Math, tau=2*PI
function group(x,y,s,a,draw,sy=s){
 ctx.save();ctx.translate(x,y);ctx.rotate(a);ctx.scale(s,sy);draw();ctx.restore()
}
function rect(x,y,w,h,c,r=0){
 ctx.fillStyle=c;ctx.beginPath();ctx.roundRect(x,y,w,h,r);ctx.fill()
}
function oval(x,y,w,h,c,a=0){
 ctx.beginPath();ctx.ellipse(x,y,w,h,a,0,tau);ctx.fillStyle=c;ctx.fill()
}
function shape(d,c,stroke,width=4){
 const p=new Path2D(d)
 if(c){ctx.fillStyle=c;ctx.fill(p)}
 if(stroke){ctx.lineJoin='round';ctx.lineCap='round';ctx.strokeStyle=stroke;ctx.lineWidth=width;ctx.stroke(p)}
}
const line=(d,c,w)=>shape(d,null,c,w)
function ring(x,y,r,c,width){
 ctx.beginPath();ctx.arc(x,y,r,0,tau);ctx.strokeStyle=c;ctx.lineWidth=width;ctx.stroke()
}
function burst(x,y,r,n,col,inner=.73,phase=0){
 ctx.beginPath()
 for(let i=0;i<2*n;i++){let t=i*PI/n+phase,k=i%2?r*inner:r;ctx.lineTo(x+cos(t)*k,y+sin(t)*k)}
 ctx.closePath();ctx.fillStyle=col;ctx.fill()
}
function type(str,x,y,size,c,max=1080,align='center',ratio=1,weight=800){
 ctx.save();ctx.font=weight+' '+size+'px M';ctx.textAlign=align
 ctx.letterSpacing=(size>65?-.045*size:-.018*size)+'px'
 const bounds=ctx.measureText(str),w=bounds.width
 const sx=Math.min(ratio,max/w)
 const start=x-(align==='center'?w*sx/2:align==='right'?w*sx:0)
 if(sx<.49||(ctx.getTransform().isIdentity&&(start<0||start+w*sx>1081||y-bounds.actualBoundingBoxAscent<0||y+bounds.actualBoundingBoxDescent>canvas.height)))
  throw Error('Copy does not fit')
 ctx.translate(x,y);ctx.scale(sx,1);ctx.fillStyle=c
 if(size>65){ctx.lineJoin='round';ctx.strokeStyle=c;ctx.lineWidth=size*.031;ctx.strokeText(str,0,0)}
 ctx.fillText(str,0,0);ctx.restore()
}
function headline(text,x,y,max,size,c,align='left'){
 const words=text.split(' ');let best,score=Infinity
 ctx.font='800 '+size+'px M'
 for(let i=1;i<words.length;i++){
  const pair=[words.slice(0,i).join(' '),words.slice(i).join(' ')]
  const widths=pair.map(s=>ctx.measureText(s).width)
  const value=Math.max(...widths)
  if(value<score){score=value;best=pair}
 }
 if(!best)best=[text]
 best.forEach((s,i)=>type(s,x,y+i*size*.94,size,c,max,align,.78))
}
function sparkle(x,y,s,c){
 group(x,y,s,0,()=>shape('M0 -50 Q4 -4 40 0 Q4 4 0 50 Q-4 4 -40 0 Q-4 -4 0 -50',c))
}
function arrow(x,y,c,s=1){
 group(x,y,s,0,()=>line('M-25 0 H23 M4 -19 L23 0 4 19',c,5))
}
function pill(text,x,y,c,bg,w=520,h=98){
 rect(x-w/2,y-h/2,w,h,bg,h/2)
 type(text,x-30,y+h*.145,h*.44,c,w-133)
 arrow(x+w/2-56,y,c,h/100)
}
function tag(b,fg){
 type('Bella&Bona',58,73,43,fg,260,'left',.86)

}
function paper(fg,bg){
 rect(0,0,1080,canvas.height,bg)
}
let grain
function finish(){
 if(!grain){
  grain=document.createElement('canvas');grain.width=grain.height=240
  const p=grain.getContext('2d'),im=p.createImageData(240,240)
  let seed=762
  for(let i=0;i<im.data.length;i+=4){
   seed^=seed<<13;seed^=seed>>>17;seed^=seed<<5
   const c=seed%2?255:0
   im.data.set([c,c,c,seed>>>29],i)
  }
  p.putImageData(im,0,0)
 }
 ctx.fillStyle=ctx.createPattern(grain,'repeat');ctx.fillRect(0,0,1080,canvas.height)
}
function smile(x,y,s=1,blink=false,happy=true){
 group(x,y,s,0,()=>{
  for(const a of [-1,1]){
   if(blink)line('M'+(a*32-11)+' -3 q11 -16 22 0',K,7)
   else oval(a*32,-9,7,17,K)
  }
  line(happy?'M-19 15 Q0 44 19 15':'M-18 25 Q0 7 18 25',K,6)
 })
}
function tomato(x,y,s,a=0){
 group(x,y,s,a,()=>{
  oval(0,0,51,48,R);oval(-3,-3,43,40,'#ff5532')
  for(let i=0;i<3;i++)group(0,0,1,i*tau/3,()=>{
   shape('M-5 -3 Q-45 -8 -22 -28 Q0 -42 20 -30 Q34 -13 -5 -3','#a01f14')
   for(let j=0;j<3;j++)oval(-14+12*j,-17-4*(j%2),3,6,Y,j-1)
  })
  oval(0,0,8,7,C)
 })
}
function leaf(x,y,s,a,c=G){
 group(x,y,s,a,()=>{
  shape('M0 0 Q-46 -14 -15 -73 L-4 -95 Q60 -32 0 0',c)
  line('M0 -4 Q12 -43 -3 -72 M5 -29 L-9 -44 M4 -47 L15 -62',c===L?G:M,3)
 })
}
function fork(x,y,s,a,c=K){
 group(x,y,s,a,()=>{
  rect(-10,-8,20,251,c,10)
  rect(-31,-41,62,47,c,21)
  for(let i=0;i<4;i++)rect(-31+17*i,-113,11,101,c,6)
 })
}
// Overhead bowl, radius 240. Distinct grains, greens, radish, avocado, egg and falafel.
function lunch(x,y,s,a=0,kind=0){
 group(x,y,s,a,()=>{
  oval(8,16,243,243,K);oval(0,0,241,241,C);ring(0,0,227,'#efca91',4)
  oval(0,0,216,216,kind===1?Y:'#f6d79d')
  ctx.save();ctx.beginPath();ctx.arc(0,0,215,0,tau);ctx.clip()
  for(let i=0;i<170;i++){
   const r=206*Math.sqrt(i/170),t=i*2.4
   oval(cos(t)*r,sin(t)*r,9,4,i%4?C:'#e5af60',t*4)
  }
  for(let j=0;j<15;j++){
   const a=j*.24-2.6
   leaf(131*cos(a),131*sin(a),1.25,a+1.6+.3*sin(6*j),[G,T,'#529e27'][j%3])
  }
  for(let i=0;i<8;i++){
   group(-127,-95+i*15,.88,-.65+.08*i,()=>{
    shape('M-80 -22 Q-4 -99 76 -22 Q4 -57 -80 -22',i%2?O:Y)
   })
  }
  for(let j=0;j<5;j++){
   group(16+j*18,-106+j*5,1,-.38,()=>{
    shape('M4 78 C-79 54 -63 -79 3 -91 Q-49 -7 4 78',G)
    shape('M3 73 C-69 45 -56 -75 3 -91 Q-35 3 3 73',j%2?M:L)
   })
  }
  for(let j=0;j<4;j++){
   const a=j*1.6+.8
   group(-58+cos(a)*53,38+sin(a)*54,1,j,()=>{
    oval(3,5,45,46,B);oval(0,0,44,43,kind===2?O:'#c36920')
    for(let i=0;i<25;i++){
     const r=Math.sqrt(i/25)*39,t=i*2.4
     oval(cos(t)*r,sin(t)*r,5,3,[Y,B,'#904311',G][i%4],i)
    }
   })
  }
  for(let j=0;j<4;j++){
   oval(-168+j*18,53+j*26,39,39,'#e73552')
   oval(-168+j*18,53+j*26,34,34,'#ffd9d5')
   oval(-168+j*18,53+j*26,20,20,W)
  }
  tomato(150,-40,.88,.4);tomato(122,29,.91,-.6);tomato(35,154,.91,.3)
  if(kind===1){
   for(let i=0;i<4;i++){ring(73+i*20,77+11*sin(i),39,'#951847',10);ring(73+i*20,77+11*sin(i),33,P,3)}
  }else{
   shape('M33 126 C-22 81 53 24 113 55 S146 151 94 147 Q48 155 33 126',W)
   oval(78,100,34,33,Y);oval(87,91,9,5,C,-.6)
  }
  leaf(-7,16,.91,-.25,T);leaf(-6,19,.78,1.12,G)
  for(let j=0;j<33;j++)oval(128*cos(j*2.23),135*sin(j*4.38),5,2.4,j%3?K:C,j)
  ctx.restore()
 })
}
function bowl(x,y,s,a=0,kind=0,face=false){
 group(x,y,s,a,()=>{
  shape('M-220 0 Q-205 165 -65 175 H65 Q205 165 220 0',kind?P:L)
  shape('M-220 0 Q-185 149 -34 174 Q-194 172 -220 0',G)
  oval(0,0,220,58,K);oval(0,-7,214,53,C)
  for(let i=0;i<10;i++)leaf(-140+i*33,3,.8+.36*sin(i),i*.25-1,[M,T,G][i%3])
  tomato(-99,-34,.98,.4)
  oval(9,-38,73,49,C,-.55);oval(10,-36,32,31,Y)
  tomato(99,-20,.8,1)
  for(let i=0;i<4;i++)line('M-80 '+(i*9-22)+' q32 -45 94 9',O,7)
  shape('M-220 0 Q0 75 220 0 Q218 20 195 31 Q0 88 -195 31 Z',kind?P:L)
  if(face)smile(0,100,1.2)
 })
}
