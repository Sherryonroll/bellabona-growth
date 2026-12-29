// The format and narrative are independent. Shared art, different framing and beats.
const moods={
 resignation:[L,P,C,Y],chat:[L,P,C,L],orders:[P,L,P,Y],desks:[C,Y,P,L],
 tastes:[P,L,Y,P],budget:[P,L,C,P],return:[L,Y,P,C],expedition:[C,P,L,Y],
 shift:[P,Y,C,L],seat:[L,P,Y,P],table:[C,P,L,Y]
}
const cues={chat:[.19,.39,.61,.8],orders:[.22,.44,.63,.79],desks:[.2,.43,.66,.81],
 tastes:[.18,.4,.6,.77],budget:[.24,.43,.62,.83],return:[.23,.42,.6,.79],
 expedition:[.22,.45,.65,.82],shift:[.24,.46,.64,.8],seat:[.18,.38,.59,.78]}
const opening={resignation:0,chat:3,orders:0,desks:1,tastes:0,budget:0,return:3,expedition:0,shift:2,seat:1,table:1}
function square(b,i){
 const still=b.format==='Static',v=b.variation
 if(!v&&still&&b.story==='budget')return budgetPoster(b)
 if(!v&&!still&&b.story==='orders')return carousel(b,i)
 const k=still?opening[b.story]:i,flip=v===1||(!v&&['chat','shift','tastes','expedition'].includes(b.story)&&!still&&i===1)
 const bg=moods[b.story][(i+v+(still&&['expedition','return'].includes(b.story)?1:0))%4],color=G
 rect(0,0,1080,1080,bg);tag(b,G)
 const title=!i?b.hook:subtitle(b,null,i)
 const alt=v===2
 const centre=alt||b.story==='tastes'||b.story==='chat'
 fit(title,centre?540:55,flip?759:228,969,248,G,123,centre?'center':'left')
 if(alt){
  rect(0,366,1080,524,C)
  for(let n=0;n<19;n++){oval(n*60,366,31,13,C);oval(n*60,890,31,13,C)}
 }
 const scale=flip?.86:alt?.89:.943
 const artY=flip?357:636
 group(540,artY,scale,alt?-.065:0,()=>art(b,k,1,1.34+.42*i+v))
 if(b.story==='budget')ribbon(words(b,'Beispielrechnung','Worked example'),815,flip?563:398,393,G,L,-.055,36)
 if(!still&&i<3){
  const cue=words(b,{
   resignation:['Brief öffnen','Und jetzt?','Zurück zum Brot?'],
   chat:['Chat öffnen','Ping!','Wer kommt mit?'],
   desks:['Zum Dienstag','Wer kommt?','Portionen zählen'],
   tastes:['Was gibt’s?','Deine Wahl','An den Tisch'],
   budget:['Mit '+b.rate+' % rechnen','Und bei '+(b.rate+10)+' %?','Vier Wochen später'],
   return:['Nach dem Lunch','Wohin damit?','Noch mal!'],
   expedition:['Los geht’s','Nächster Halt','Fast da!'],
   shift:['Wann schließt sie?','Und danach?','Bedarf klären'],
   seat:['Erste Pause','Platz machen','Bitte setzen']
  }[b.story]||['Weiter','Und dann?','Fast da!'],{
   resignation:['Open letter','Now what?','Back to bread?'],
   chat:['Open chat','Ping!','Who’s in?'],
   desks:['See Tuesday','Who’s in?','Count portions'],
   tastes:['On the menu','Your pick','To the table'],
   budget:['Try '+b.rate+'%','What about '+(b.rate+10)+'%?','Four weeks later'],
   return:['After lunch','Where next?','Go again!'],
   expedition:['Let’s go','Next stop','Almost there!'],
   shift:['Closing time?','What happens next?','Check the gap'],
   seat:['First break','Make room','Take a seat']
  }[b.story]||['Swipe','What next?','Almost there!'])[i]
  type(cue,58,1010,41,color,576,'left');arrow(687,997,G)
 }else{
  squareCTA(b,still,centre)
 }
 if(!still)type('0'+(i+1)+'  /  04',1022,1009,34,G,162,'right')
}
// Cinematography for the editorial food cut. Crop only food panels, never diners.
function tastingCut(b,t,k,u){
 const split=540+140*sin(t*3)
 if(k===0){
  photo(0,0,0,split,1920,1.04+u*.16)
  photo(5,split,0,1080-split,1920,1.2-u*.16)
  rect(split-8,0,16,1920,C)
 }else if(k===1||k===2){
  photo(k===1?0:5,0,0,1080,1920,1.18-u*.11)
  if(k===1)chilli(540+260*sin(t*4),1120,1.66,.52*sin(t*6))
  else for(const [x,y] of [[225,862],[778,1095],[654,897]])sparkle(x,y,.76+.42*sin(t*7+x),L)
 }else{
  rect(0,0,1080,1920,P)
  for(const d of [-1,1])medallion(d<0?0:5,540+d*(268+120*(1-u)),1012+d*84,246)
  fork(266,1396,1.55,-.33);fork(831,1426,1.65,.43)
 }
 ribbon('Bella&Bona',540,292,383,C,G,-.04,55)
 group(540,551,1,-.04,()=>{
  rect(-482,-174,964,348,k===3?G:C,24)
  fit(k?subtitle(b,null,k):b.hook,0,0,897,307,k===3?C:G,135,'center')
 })
}
// Match the last incoming bubble to a pink table. The typing dots become settings.
function chatClose(b,t,p){
 rect(0,0,1080,1920,L)
 const open=ease(p,.02,.43),arrive=ease(p,.24,.68)
 const edge=66-155*open
 rect(edge,125-270*open,1080-2*edge,1490+710*open,G,95)
 rect(edge+16,141-270*open,1048-2*edge,1458+710*open,C,85)
 rect(413,166-270*open,254,36,G,22)
 type('Bella&Bona',518,313,62,G,460,'center',.87)
 fit(subtitle(b,null,3),514,485,806,239,G,122,'center')
 group(520-96*(1-open),875+148*(1-open),.93,-.065*(1-open),()=>{
  for(let i=0;i<6;i++){
   const a=i*PI/3+PI/6
   const pop=ease(p,.14+i*.047,.32+i*.047)
   if(pop)chair(cos(a)*(439+70*(1-pop)),sin(a)*(222+90*(1-pop)),a+PI/2+(1-pop)*.36,.74*pop,Y)
  }
  const w=301+77*open,h=72+92*open
  rect(-w,-h,2*w,2*h+9,G,h)
  rect(-w+6,-h+6,2*w-12,2*h-12,P,h)
  shape('M-196 33 L-265 '+(108+108*open)+' -68 43Z',P)
  for(let i=0;i<6;i++){
   const a=i*PI/3+PI/6
   const x=mix(86*(i%3-1),cos(a)*278,arrive)
   const y=mix(12*sin(t*7-i%3),sin(a)*83,arrive)
   if(arrive<.26)oval(x,y,21,21,G)
   if(arrive)lunch(x,y,.267*arrive,a+.16*(1-arrive),i%3)
  }
  if(arrive>.75){leaf(0,1,.67,.67,T);leaf(0,1,.77,-.65,G)}
 })
 for(const d of [-1,1])sparkle(515+d*327,728+d*32,arrive*(.73+.16*sin(7*t)),G)
 closingCopy(b,p,.39)
}
function closingCopy(b,p,start){
 const inView=ease(p,start,start+.10)
 group(0,42*(1-inView),1,0,()=>{
  ctx.globalAlpha=inView
  fit(offer(b),517,1201,820,82,G,66,'center')
  pill(b.cta,517,1321,L,G,729,120)
 })
}
function seatClose(b,t,p){
 rect(0,0,1080,1920,P)
 const lift=ease(p,.09,.57),turn=ease(p,.26,.61)
 for(let j=0;j<20;j++)rect(-46+j*67,1548+28*sin(j*1.6+t),54,480,G,27)
 type('Bella&Bona',518,311,62,G,477,'center',.87)
 const waiting=p<.43
 fit(waiting?words(b,'Ist hier noch frei?','Is this seat taken?'):subtitle(b,null,3),517,467,806,193,G,113,'center')
 group(519,880,.95+.05*lift,0,()=>{
  oval(0,237,301,35,'#eb80ab')
  // An empty chair with a high-contrast cut-paper border.
  for(const d of [-1,1]){
   rect(178*d-19,-138,38,383,G,12)
   rect(178*d-30,-150,60,399,G,15)
  }
  rect(-239,-231,478,222,G,58);rect(-226,-218,452,196,Y,49)
  rect(-271,4,542,107,G,42);rect(-260,16,520,82,C,32)
  if(turn){
   ctx.save();ctx.globalAlpha=turn;ctx.strokeStyle=G;ctx.lineWidth=7
   ctx.setLineDash([24,19]);ctx.lineDashOffset=-67*t
   ctx.beginPath();ctx.roundRect(-302,-260,604,406,79);ctx.stroke();ctx.restore()
   sparkle(0,-120,.97+.23*sin(t*5),G)
   for(const d of [-1,1])sparkle(329*d,-156*d,.82,C)
  }
  // The collar leads. Sleeves lag the upwards pull as the coat swings away.
  group(-94*lift-882*turn,-42-84*lift-29*sin(turn*PI),.99-.14*lift,-.12-.29*turn,()=>{
   for(const d of [-1,1])group(d*104,-141,d,.25*sin(lift*PI)*d,()=>{
    shape('M-8 -3 Q59 -12 78 71 L119 281 40 310 -36 84Z',G,K,7)
    line('M32 278 L112 252',L,7)
   },1)
   shape('M-63 -185 L-147 -136 -153 239 -21 229 4 200 30 233 145 241 140 -141 63 -185Z',G,K,7)
   shape('M-64 -185 H63 L0 -16Z',C)
   shape('M-66 -186 L-104 -129 -60 -108 -76 -89 2 -12Z',T)
   shape('M62 -185 L106 -131 61 -109 77 -91 1 -11Z',T)
   line('M0 -22 V195 M57 93 H111 M-115 93 H-58',L,5)
   for(let j=0;j<3;j++)oval(21,19+66*j,10,10,Y)
  })
 })
 closingCopy(b,p,.48)
}
function reels(b,t){
 if(b.story==='resignation'&&b.variation===0)return film(b,t)
 const time=t/b.seconds,marks=cues[b.story]||[.21,.41,.62,.79]
 const beat=marks.filter(q=>time>=q).length
 const local=(time-([0,...marks][beat]))/([...marks,1][beat]-[0,...marks][beat])
 const u=ease(local,0,.84),ending=beat===4,alt=b.variation
 const k=ending?3:beat
 const theme=b.story
 if(theme==='chat'&&beat>=3)return chatClose(b,t,(time-marks[2])/(1-marks[2]))
 if(theme==='seat'&&beat>=2)return seatClose(b,t,(time-marks[1])/(1-marks[1]))
 const cycle=theme==='shift'?[0,1,2,3]:alt===1?[1,0,2,3]:alt===2?[2,0,1,3]:[0,1,2,3]
 const pose=cycle[k]
 if(!ending&&['tastes','table'].includes(theme)&&alt===0)return tastingCut(b,t,k,u)
 const bg=moods[theme][(pose+alt)%4]
 rect(0,0,1080,1920,ending?G:bg)
 const color=ending?C:G
 const flipped=!ending&&(alt===1||(['return','shift','desks'].includes(theme)&&beat===2)||
    (theme==='seat'&&beat<2)||(theme==='expedition'&&beat===1))
 if(!ending){
  if(theme==='chat'){
   rect(66,125,948,1490,G,95);rect(82,141,916,1458,C,85)
   rect(413,166,254,36,G,22)
  }else if(theme==='budget'){
   rect(0,0,1080,371,G)
   for(let j=0;j<20;j++)oval(j*58,371,30,17,bg)
  }else if(theme==='shift'){
   for(let j=0;j<8;j++)rect(0,j*45-181+16*sin(t),1080,40,G)
  }else if(theme==='return'){
   for(let j=0;j<11;j++){
    const x=540+486*sin(j*2.7+t*.85),y=788+627*cos(j*1.53+t)
    if(x<85||x>984||y<193||y>1328)ring(x,y,22+j*4,T,4)
   }
  }else if(theme==='expedition'){
   for(let j=0;j<44;j++)oval(52+14*sin(j*.47+t),196+j*32,7,7,G)
  }
 }
 const tagY=319
 type('Bella&Bona',526,tagY,61,!ending&&theme==='budget'?L:color,500,'center',.87)
 const anchor=flipped?1092:theme==='budget'?520:529
 if(!ending){
  const line=beat?subtitle(b,null,pose):b.hook
  const equation=theme==='budget'&&beat>0&&(pose===1||pose===2)
  fit(line,516,anchor,theme==='chat'?789:814,equation?132:theme==='budget'?258:324,G,equation?103:theme==='budget'?127:146,'center')
  if(theme==='budget')ribbon(words(b,'Beispielrechnung','Worked example'),540,flipped?835:734,457,C,G,-.04,40)
 }else{
  if(theme==='shift'||theme==='expedition'){
   fit(subtitle(b,null,3),513,1049,794,186,C,84,'center')
   if(theme==='shift')fit(offer(b),514,1203,773,69,L,58,'center')
   pill(b.cta,516,theme==='shift'?1320:1230,G,P,701,117)
  }else{
   const line=b.cta_key!=='Büro-Lunch planen'?offer(b):theme==='return'?
    words(b,'Eine Schale. Viele Pausen.','One bowl. Many breaks.'):
    words(b,'Alle wählen selbst.','Everyone chooses.')
   fit(line,520,1091,807,105,C,79,'center')
   pill(b.cta,520,1231,G,P,706,120)
  }
 }
 const y=ending?(['shift','expedition'].includes(theme)?644:703):flipped?646:theme==='budget'?1040:982
 const enter=ease(local,0,.19)
 let a=0,dx=0,dy=0,s=1
 if(theme==='expedition')dx=(1-enter)*-430
 else if(theme==='desks')a=(1-enter)*-.22
 else if(theme==='chat')dy=(1-enter)*143
 else if(theme==='orders')a=.042*sin(t*4)
 else if(theme==='seat')dx=(1-enter)*250
 else if(theme==='return')dy=22*sin(t*4)
 else if(theme==='shift')s=.9+.1*enter
 else if(theme==='tastes'||theme==='table')s=.81+.2*enter
 else dy=-133*(1-enter)
 if(!ending){
  if(theme==='orders'&&k<2)s=1+.22*u
  if(theme==='return')s=flipped?.96:1.07+.12*sin(u*PI)
  if(theme==='desks')s=flipped?.97:1.13
  if(theme==='shift'&&k===1)s=.94+.09*u
  if(theme==='shift'&&k===2)s=.895
  if(theme==='expedition'&&k===0)s=1.05
  if(theme==='chat')s=.91
  if(theme==='seat')s=.84
 }
 if(ending){
  oval(540,y,501,['shift','expedition'].includes(theme)?257:292,L)
  s=.85;dy=0;dx=0
 }
 if(!ending&&theme==='expedition')s*=.939
 if(ending&&theme==='budget')ribbon(words(b,'Beispiel · 4 Dienstage','Example · 4 Tuesdays'),540,976,507,G,L,0,39)
 // Anticipation and a damped landing keep paper props moving through the cut.
 const settle=1+.095*Math.sin(local*12)*Math.exp(-local*4.6)
 group(540+dx,y+dy,s*(alt===2?.86:.98)*settle,a,()=>art(b,pose,u,t))
 if(!ending){
  if(theme==='budget'&&k<3){
   const ratio=(b.rate+(pose===2?10*u:0))/100
   rect(175,1330,730,15,'#baa684',7)
   rect(175,1330,730*ratio,15,G,7)
   oval(175+730*ratio,1337,26,26,G)
  }
  for(let j=0;j<4;j++)rect(340+104*j,1490,89,10,j<=beat?G:'#fff9e8',5)
 }
 // Each story has its own recurring lower edge, outside the essential caption area.
 group(540,1784,1,0,()=>{
  const accent=ending?P:G
  if(theme==='shift')for(let j=-4;j<=4;j++)rect(j*150-69,-40+52*cos(j+t),135,280,accent,20)
  else if(theme==='orders'||theme==='budget')for(let j=-4;j<=4;j++)pencil(j*168,86+60*sin(t*3+j),1,.21)
  else if(theme==='seat')for(let j=-3;j<=3;j++)chair(j*206,48+44*cos(t+j),.4*sin(t*2+j),1.2,accent)
  else if(theme==='desks')for(let j=-3;j<=3;j++)group(j*178,30+39*sin(t*3+j),1,0,()=>{
   rect(-65,-76,130,227,accent,29)
   line('M-29 -12 l22 25 40 -52',ending?G:C,14)
  })
  else if(theme==='chat')for(let j=-2;j<=2;j++)group(j*268,15+58*sin(j+t*4),1,0,()=>{
   rect(-122,-44,244,138,accent,60)
   for(let i=-1;i<=1;i++)oval(i*46,22+10*sin(t*8-i),14,14,ending?G:L)
  })
  else if(theme==='expedition')for(let j=-3;j<=3;j++)fork(j*194,11+55*cos(t*4+j),1.32,-.33,accent)
  else for(let j=-3;j<=3;j++)leaf(j*187,195,3.8,.26*sin(j+t),j%2?T:accent)
 })
 if(beat&&local<.085){
  const r=ease(local,0,.085)
  group(-240+1680*r,960,1,-.15,()=>rect(-143,-1230,286,2460,beat%2?P:L))
 }
}
function compose(b,t,i){
 if(b.format==='Video')reels(b,t)
 else square(b,i)
 finish()
}
