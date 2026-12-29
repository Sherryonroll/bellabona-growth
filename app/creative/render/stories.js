// Scene coordinates use a shared table centre. Every prop is drawn locally.
function mail(b,k,u,t){
 if(k===0){
  group(0,20,1,-.12+.05*sin(6*t),()=>{
   shape('M-325 -75 L0 -278 325 -75 V198 H-325 Z',O,K,7)
   rect(-272,-160-45*u,544,330,C,5)
   for(let j=0;j<4;j++)rect(-213,-120+j*43-45*u,392-j*28,12,G,5)
   shape('M-325 -75 L0 74 325 -75 V198 H-325Z',Y,K,7)
   shape('M-325 198 L0 23 325 198Z',Y,K,6)
   burst(0,44,70,21,R,.9);sparkle(0,44,.8,C)
  })
  pencil(384,-64,.79,.42)
 }else if(k===1){
  group(-161,38,.96,-.13,()=>{
   rect(-284,-236,560,432,C,9)
   type(words(b,'KÜNDIGUNG','NOTICE'),-225,-139,46,G,410,'left')
   for(let j=0;j<3;j++)rect(-225,-100+j*42,379-j*42,8,G,4)
   type(words(b,'Dein Pausenbrot.','Your sandwich.'),-225,92,50,K,440,'left')
   line('M-215 119 Q0 96 205 115',R,7)
  })
  sandwich(275,52,.67,.11,t,true)
 }else if(k===2){
  lunch(-176,16,1.03,-.33);lunch(188,-24,.96,.53,1);sparkle(60,-233,.72,G)
 }else{
  oval(0,210,310,47,O);sandwich(0,-16,.92,.05*sin(6*t),t,false,1)
  for(const d of [-1,1])sparkle(336*d,-82*d,.85,G)
 }
}
function departure(b,t){
 rect(-383,154,762,45,K,20)
 group(180,14,1,.08,()=>{
  rect(-165,-36,330,183,O,3);rect(-176,-51,352,39,Y)
  rect(-50,-5,100,24,K,8)
  pencil(0,-138,.58,.35)
  leaf(-70,-39,1.87,-.48,G);leaf(-69,-31,1.44,.38,T)
 })
 sandwich(-168,-19,.87,-.085,t,true)
 group(299,-85,1,.13,()=>{
  rect(-124,-114,248,203,P);rect(-48,-127,96,23,C)
  type(words(b,'Tschüss!','Bye!'),0,11,53,G,216)
  line('M-75 34 Q0 19 75 28',R,6)
 })
}
function chair(x,y,a,s,c,coat=false){
 group(x,y,s,a,()=>{
  rect(-72,-60,144,133,K,32);rect(-68,-64,136,127,c,32)
  rect(-80,-89,160,40,K,17);rect(-77,-94,154,38,c,17)
  if(coat){
   shape('M-46 -101 L-90 -68 -102 24 -71 38 -54 -14 -54 67 H50 L50 -14 70 42 100 27 82 -69 36 -101Z',G)
   shape('M-41 -96 L-18 -103 0 -47 16 -103 40 -96 15 -20 0 -46 -10 -15Z',L)
   for(let i=0;i<3;i++)oval(0,-12+26*i,5,5,C)
  }
 })
}
function tableScene(b,k,u,t){
 const seat=b.story==='seat',chat=b.story==='chat'
 const chosen=seat?2:0
 for(let j=0;j<6;j++){
  const a=j*PI/3+PI/6
  const d=seat&&j===chosen
  const spin=chat&&k===2?u*tau*1.5:0
  chair(cos(a)*407,sin(a)*216+(d&&k===2?22*u:0),a+PI/2+spin,.7,d?P:Y,d&&k<2)
 }
 rect(-355,-152,710,324,K,151);rect(-355,-164,710,318,chat?P:C,151)
 if(chat)shape('M-240 111 L-296 213 -97 142Z',P)
 if(seat&&k===2){
  group(-235-100*u,128-160*u,1,-.41-.56*u,()=>{
   shape('M-46 -101 L-90 -68 -102 24 -71 38 -54 -14 -54 67 H50 L50 -14 70 42 100 27 82 -69 36 -101Z',G)
   line('M-41 -96 L0 -47 40 -96',L,11)
  })
 }
 for(let j=0;j<6;j++){
  const a=j*PI/3+PI/6,d=seat&&j===chosen
  if(d&&k<3){
   const x=cos(a)*265,y=sin(a)*85
   oval(x,y,63,63,P);ring(x,y,65,G,7);sparkle(x,y,.78,G);continue
  }
  const s=.263*(.66+.34*ease(u,0,.7))
  lunch(cos(a)*265,sin(a)*85,s,a,j%3)
 }
 leaf(0,0,.72,.48,T);leaf(0,0,.68,-.76,G)
}
function message(b,k,u,t){
 const en=b.language==='en-GB'
 if(b.format==='Static'){
  group(-211,-15,1,-.12,()=>{
   rect(-194,-232,394,489,G,63);rect(-176,-214,358,452,C,50)
   rect(-69,-199,138,21,G,12)
   for(let j=0;j<3;j++){
    rect(-141+j%2*92,-136+j*80,206,60,j===2?P:L,33)
    for(let i=0;i<3;i++)oval(-74+i*35+j%2*92,-106+j*80,8,8,G)
   }
   type('12:00',0,190,49,G,235)
  })
  group(473,-29,1,0,()=>shape('M-527 -23 H-434 V-71 L-349 5 -434 78 V29 H-527Z',G))
  lunch(269,-7,.88,.26)
  sparkle(373,-218,.76,G);sparkle(131,171,.6,G)
  return
 }
 if(k===3){tableScene(b,k,u,t);return}
 const lines=[en?'Any updates?':'Gibt’s Neuigkeiten?',en?'Anyone?':'Jemand da?',en?'Lunch is here!':'Essen ist da!']
 for(let j=0;j<=k;j++){
  const big=j===2
  group((j%2?144:-117)+(j===k?(1-u)*108:0),-152+150*j,big?1.13:1,big?-.065:.01,()=>{
   const color=big?P:C
   rect(-264,-62,541,132,G,58)
   rect(-259,-61,530,122,color,56)
   shape('M-213 20 L-258 88 -128 41Z',color)
   type(lines[j],-205,16,49,G,447,'left')
  })
 }
 if(k<2)group(225,166,.9,0,()=>{
  rect(-145,-66,290,130,G,66)
  for(let i=0;i<3;i++)oval(-64+64*i,sin(t*6-i)*12,19,19,C)
 })
 else for(let j=0;j<3;j++){
  const x=[284,381,319][j],y=-169+j*161
  group(x,y,.6+.49*ease(u,j*.18,j*.18+.32),.14*sin(t*4+j),()=>{
   oval(0,0,53,53,G)
   line('M-23 0 l16 17 31 -36',L,11)
  })
 }
}
function orderPile(b,k,u,t){
 if(k>=2){
  if(k===2){
   for(let j=0;j<3;j++){
    const x=(j-1)*302
    group(x,28-66*sin(j*1.57),.85,.13*sin(t+j),()=>choiceMeal(0,0,j))
    oval(x,183,31,31,G);line('M'+(x-13)+' 184 l10 10 18 -22',L,7)
   }
  }else{
   lunch(-293,23,.71,.46);lunch(293,50,.72,-.3,1)
   receipt(0,0,1.14,.095*sin(t*4),2)
  }
  return
 }
 const spread=(k?1.1:.34)+.18*u
 for(let i=-3;i<=3;i++)group(i*54*spread,45,1,i*.33*spread,()=>{
  rect(-130,-251,260,361,[P,Y,L][i+3-(Math.floor((i+3)/3)*3)],5)
  for(let j=0;j<7;j++)rect(-103,-212+38*j,151+32*cos(j),12,G,5)
 })
 if(b.format==='Static'&&!b.food_only){
  group(-283,-52,.88,-.15,()=>{
   rect(-164,121,360,235,R,96)
   rect(-53,82,106,120,'#ffaf70',48)
   head(0,0,1.02,-.09,t,false,.1,false,1)
  })
 }
 receipt(b.format==='Static'?88:16,54,1.26,.1*sin(6*t),k)
 pencil(302,-44,.96,.4+.14*sin(t*6))
 if(k===1)group(245,130,.75,.22,()=>{
  rect(-126,-111,252,205,L)
  for(let i=1;i<5;i++)ring(0,-6,16*i,'#aa2852',7)
  line('M-80 -79 L86 75 M-83 75 L84 -77',R,15)
 })
}
function desks(b,k,u,t){
 const days=words(b,['MO','DI'],['MON','TUE'])
 group(0,10,1,-.04,()=>{
  rect(-364,-221,741,477,K,27);rect(-375,-236,741,477,C,27)
  rect(-375,-236,741,96,G,[27,27,0,0])
  for(const x of [-282,282])rect(x-15,-269,30,74,Y,13)
  type(days[+(k>0)],0,-170,58,C,375)
  for(let j=0;j<8;j++){
   const x=(j%4-1.5)*171,y=-45+Math.floor(j/4)*176
   const on=k===0?j===1||j===7:k===1?u>j*.106:true
   if(k===3||(k===2&&.81*u>j*.147)||b.format==='Static'&&j%3===0)lunch(x,y,.306,t*.28+j,j%3)
   else{
    chair(x,y+5,.06*sin(t*3+j),.71,on?P:'#e0d9ba')
    if(on){oval(x,y,30,30,G);line('M'+(x-14)+' '+y+' l11 11 19 -23',L,6)}
   }
  }
 })
 if(k===3)fork(394,35,.83,.16)
}
function chilli(x,y,s,a){
 group(x,y,s,a,()=>{
  shape('M-110 75 C-3 72 5 -72 67 -60 C124 -52 112 27 57 53 Q-4 107 -110 75',R,K,5)
  line('M57 -47 Q95 -65 95 -93',G,19)
  line('M8 32 Q40 17 51 -14',P,9)
 })
}
function flavours(b,k,u,t){
 if(b.format==='Static'){
  for(const [i,x,y] of [[0,-302,52],[5,304,52]]){
   medallion(i,x,y,185)
   sparkle(x*1.14,-181,.65,G)
  }
  lunch(0,-39,.85,.1,2);chilli(92,126,.86,-.18)
 }else if(k===0&&b.format==='Carousel'){
  medallion(0,-83,9,241);chilli(223,-21,1.4,-.23);sparkle(253,149,.8,G)
 }else if(k===1){
  medallion(0,-214,-2,196);medallion(5,214,-2,196)
  chilli(120*sin(t*4),-25,1.4,-.23+.28*sin(5*t))
 }else if(k===2){
  medallion(5,0,3,242)
  fork(-306,0,1.14,-.27);fork(306,0,1.14,.27)
  sparkle(269,-196,.88,C)
 }else{
  const side=269+34*(1-u)
  oval(0,28,482,235,G)
  medallion(k?5:0,-side,46,149)
  medallion(k?0:5,side,46,149)
  lunch(0,-30,.89,.16*sin(2*t),2)
  chilli(64,126,.86,-.18)
 }
}
function finance(b,k,u,t){
 const en=b.language==='en-GB',a=sums(b),p=k===2?a.q:a.p
 group(0,0,1,.035*sin(t*2),()=>{
  rect(-346,-233,706,475,K,16);rect(-357,-245,706,475,C,16)
  for(let i=0;i<12;i++)oval(-303+i*55,229,16,16,K)
  type(en?'EMPLOYER CONTRIBUTION':'ARBEITGEBERZUSCHUSS',0,-169,36,G,625)
  if(k===0){
   fit(a.unit,0,-38,488,179,G,177,'center')
   type(en?'per meal':'pro Essen',0,82,47,G,447)
   type(a.base,0,162,36,G,612)
  }else if(k<3){
   fit(p+' × '+a.unit,0,-65,600,128,G,125,'center')
   rect(-287,22,574,4,G)
   type(en?'Per Tuesday':'Pro Dienstag',-276,124,39,G,238,'left')
   type(euro(b,p*b.cents),266,140,96,G,301,'right',.84)
  }else{
   for(let j=0;j<2;j++){
    const y=-38+153*j
    type((b.rate+10*j)+a.pct,-268,y,59,G,190,'left')
    arrow(-47,y-19,G,.78)
    type(j?a.five:a.four,273,y+6,91,G,281,'right',.83)
   }
  }
 })
 pencil(361,63,.83,.32+.1*sin(t*4))
}
function journey(b,k,u,t){
 if(k>0)for(let i=0;i<24;i++){
  const a=i/24*tau+t*.55
  if(i%8===0)group(cos(a)*367,sin(a)*211,.8,a+PI/2,()=>arrow(0,0,G))
  else oval(cos(a)*367,sin(a)*211,7,7,G)
 }
 if(k===1)for(let j=0;j<3;j++)group(0,89-j*62-(1-ease(u,j*.23,j*.23+.48))*220,.88,.03,()=>{
  shape('M-220 0 Q-205 134 -65 145 H65 Q205 134 220 0Z',j%2?G:P,K,6)
  oval(0,0,218,40,C)
 })
 if(k===2)for(let i=0;i<10;i++)ring(261*cos(i*2.1),173*sin(i*2.1)-45*u,20+i*2,T,6)
 if(k!==1){
  group(0,-24+19*sin(t*4),1.08,-.075*cos(t*4),()=>{
   line('M-146 89 Q-297 93 -302 -45 M149 49 Q274 47 288 -105',K,13)
   oval(-301,-46,24,24,K);oval(288,-105,24,24,K)
   if(k===2){
    shape('M-220 0 Q-205 165 -65 175 H65 Q205 165 220 0',C,K,6)
    oval(0,0,221,56,G);oval(0,0,208,42,P)
    smile(0,89,1.4,true)
    for(let i=0;i<6;i++)ring(105*cos(i*3.3),-50-i*15-37*u,15+i*3,G,5)
   }else bowl(0,0,1,0,k%2||k===0,true)
  })
 }
 sparkle(224,-135,.7,C)
}
function destination(b,u,t){
 // Table edge and oak legs, two place settings and the summit flag.
 for(const d of [-1,1]){
  rect(d*257-18,38,36,191,K,12)
  group(d*365,-4,.79,d*.18,()=>{
   rect(-59,-101,110,299,G,19)
   rect(-49,-87,89,217,Y,13)
   rect(-90,57,195,54,G,15)
  })
 }
 rect(-358,-122,716,265,K,74);rect(-358,-137,716,249,C,73)
 for(const d of [-1,1]){
  lunch(d*188,-13,.48+.04*ease(u,0,.7),d*(.28+u*.36),d>0?1:0)
  fork(d*314,-40,.48,-d*.13)
 }
 group(0,8-37*(1-u),.95,-.045*sin(t*4),()=>{
  oval(0,0,40,17,G);rect(-7,-238,14,244,G)
  shape('M6 -238 L188 -192 6 -143Z',R)
  line('M28 -193 l20 21 41 -41',C,10)
 })
 sparkle(-109,-197,.68+.13*sin(t*5),G)
 sparkle(247,-171,.67,G)
}
function timetable(b,u){
 const en=b.language==='en-GB'
 rect(-455,-234,910,473,G,53);rect(-445,-224,890,438,C,45)
 ribbon(en?'Example':'Beispiel',0,-154,234,G,L,0,42)
 rect(-310,-20,620,12,G,6)
 const x=-300+600*u
 rect(-300,-21,600*u,14,R,7)
 for(let i=0;i<2;i++){
  const cx=i?253:-253
  oval(cx,-15,39,39,G);oval(cx,-15,26,26,i?P:Y)
  type(en?['Canteen','Late shift'][i]:['Kantine','Spätschicht'][i],cx,89,46,G,337)
  type(en?['closes','takes a break'][i]:['schließt','macht Pause'][i],cx,147,44,G,342)
 }
 arrow(0,-15,G,1.3)
 oval(x,-15,15,15,R)
}
function shutter(b,u){
 rect(-382,-199,764,411,G,28)
 rect(-351,-136,702,309,C,6)
 bowl(-40,-31,.87,.01,1)
 for(let i=0;i<5;i++){
  const top=-141+(i+1)*65*u
  if(top>-139)rect(-351,top-62*u,702,62*u,T,4)
 }
 rect(-355,-152+325*u,710,17,Y,8)
 if(u>.57)group(0,-2,ease(u,.57,.94),-.09,()=>{
  rect(-238,-63,476,126,P,22)
  type(words(b,'Geschlossen','Closed'),0,22,61,G,429)
 })
}
function trail(b,k,u,t){
 if(k===3&&b.format!=='Static')return destination(b,u,t)
 if(b.format==='Static'){
  group(0,0,1,-.06,()=>{
   for(let i=0;i<3;i++)group(-421+279*i,-214+(i===1?-31:0),1,0,()=>{
    shape(i===1?'M0 0 L280 31 V460 L0 429Z':'M0 0 L280 -31 V398 L0 429Z',i===1?L:C,G,6)
    for(let j=0;j<5;j++)rect(36,49+j*61,196,26,'#d9dfbf',10)
   })
   for(let j=0;j<29;j++)oval(-350+j*21,87*sin(j*.36),8,8,G)
   group(-308,42,1,-.22,()=>{
    shape('M0 0 C-46 -80 -86 -103 -86 -155 A86 86 0 1 1 86 -155 Q86 -114 0 0',R)
    oval(0,-153,34,34,C)
   })
   lunch(234,-8,.77,.23)
  })
  fork(428,29,.95,.16)
  return
 }
 for(let j=0;j<11;j++){
  const x=-449+j*83,h=100+68*cos(j*2.3)
  rect(x,142-h,91,h,j%2?'#f59c72':'#e27b6b')
  shape('M'+x+' '+(142-h)+' l44 -70 47 70Z',R)
  for(let i=0;i<3;i++)rect(x+13+i*22,157-h,12,23,C)
 }
 rect(-473,142,944,23,G,12)
 for(let j=0;j<30;j++){
  const x=-410+28*j
  oval(x,52+105*sin(j*.26),7,7,j/30<u?K:C)
 }
 const x=-367+660*((k+u)/4)
 group(x,-76,.9,-.08*sin(t*8),()=>{
  rect(-7,-139,14,223,K)
  shape('M0 -139 L156 -105 0 -44Z',G)
  type('12:00',54,-94,26,C,85)
  if(k===1){
   rect(-98,-3,196,180,G,8);rect(-80,10,160,151,C,3)
   rect(-4,10,8,151,G)
   line('M-26 83 l26 -28 26 28 M0 55 v72',R,9)
  }else{
   shape('M-106 0 H8 Q8 67 83 65 Q157 65 157 136 H-115Z',Y,K,7)
   rect(-119,128,280,31,G,9)
   for(let j=0;j<3;j++)rect(-41,15+j*21,74,9,K,5)
  }
 })
 if(k!==3)group(k===2?-281:297,-105,.93,.35*sin(t*2),()=>{
  oval(0,0,120,120,C);ring(0,0,110,G,9)
  shape('M0 -94 L23 0 0 94 -23 0Z',R);shape('M0 94 L23 0 -23 0Z',G)
 })
}
function shift(b,k,u,t){
 if(b.format!=='Static'){
  if(k===1)return shutter(b,u)
  if(k===2)return timetable(b,u)
 }
 group(-133,0,1,0,()=>{
  oval(8,15,243,243,K);oval(0,0,241,241,C)
  for(let j=0;j<12;j++)group(0,0,1,j*PI/6,()=>rect(-5,-214,10,32,G,5))
  for(const [a,w,h,c] of [[.25*(k+u),19,119,G],[tau*u,13,170,R]]){
   group(0,0,1,a,()=>rect(-w/2,-h,w,h+29,c,10))
  }
  oval(0,0,18,18,K)
  if(k===0){
   ctx.save();ctx.beginPath();ctx.rect(-241,-240,482,250);ctx.clip()
   for(let j=0;j<4;j++)rect(-241,-236+j*69-240*(1-u),482,66,G,6)
   ctx.restore()
  }
 })
 for(let j=0;j<3;j++){
  const active=j===(k===3?1:(k+2)%3)
  group(273-(active?42:0),-136+138*j,.98,0,()=>{
   rect(-155,-53,310,106,active?P:C,16)
   if(j===0)burst(-96,0,27,12,R)
   else{oval(-96,0,25,25,G);oval(-82,-9,21,21,active?P:C)}
   type(words(b,['Früh','Spät','Nacht'],['Early','Late','Night'])[j],30,13,39,G,175)
  })
 }
}
function badge(b,u){
 line('M-225 -290 L0 -92 225 -290',R,36)
 group(0,60,1,-.14+.15*u,()=>{
  rect(-246,-162,520,340,K,34);rect(-256,-178,520,340,P,34)
  rect(-54,-148,108,24,G,12)
  type(words(b,'TAG 01','DAY 01'),0,62,132,G,431,'center',.87)
  sparkle(202,-116,.66,C)
 })
}
function art(b,k,u,t){
 switch(b.story){
 case 'resignation':return b.format==='Static'?departure(b,t):mail(b,k,u,t)
 case 'chat':return message(b,k,u,t)
 case 'orders':return orderPile(b,k,u,t)
 case 'desks':return desks(b,k,u,t)
 case 'budget':return finance(b,k,u,t)
 case 'return':return journey(b,k,u,t)
 case 'expedition':return trail(b,k,u,t)
 case 'shift':return shift(b,k,u,t)
 case 'seat':
  if(b.format==='Static'){
   group(-193,24,1,-.09,()=>{
    for(const d of [-1,1])rect(118*d-16,-36,32,279,G,9)
    rect(-161,-236,322,211,G,59)
    rect(-146,-222,292,183,P,48)
    sparkle(0,-128,.88,G)
    rect(-182,8,364,79,G,34);rect(-182,-1,364,67,P,34)
   })
   lunch(206,9,.89,.21)
   sparkle(94,-202,.68,G)
   return
  }
  return k===0?badge(b,u):tableScene(b,k,u,t)
 default:return flavours(b,k,u,t)
 }
}
