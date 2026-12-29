function shades(x,y,s){
 group(x,y,s,0,()=>{
  shape('M-100 -19 L-15 -19 Q-4 -13 0 -12 Q5 -14 15 -19 L100 -19 L96 -3 L89 -2 Q86 42 57 42 Q21 49 12 4 Q0 -6 -12 4 Q-21 49 -57 42 Q-86 42 -89 -2 L-96 -3Z',K)
  line('M-67 13 L-51 -5 M-48 18 L-30 -4 M36 13 L52 -5 M55 18 L73 -4',C,5)
 })
}
function receipt(x,y,s,a,mood){
 group(x,y,s,a,()=>{
  shape('M-145 -201 H145 V170 L116 150 87 170 58 150 29 170 0 150 -29 170 -58 150 -87 170 -116 150 -145 170Z',C,K,6)
  for(let j=0;j<3;j++){
   rect(-111,-163+j*29,[142,192,122][j],10,G,5)
   rect(93,-163+j*29,18,10,R,5)
  }
  if(mood===2){shades(0,-14,1.32);line('M-33 42 Q0 86 43 47',K,9)}
  else{
   smile(0,16,2,false,mood===0)
   line(mood?'M-98 -40 L-50 -54 M50 -54 L98 -40':'M-90 -50 Q-65 -74 -40 -54 M40 -54 Q65 -74 90 -50',K,9)
   if(mood)shape('M98 -82 Q50 -12 98 -6 Q145 -12 98 -82','#87deee',K,4)
  }
  for(const d of [-1,1])group(d*145,53,d,0,()=>{
   line('M0 0 Q64 31 90 -68',K,10)
   oval(90,-72,21,24,K)
  },1)
 })
}
function pencil(x,y,s,a){
 group(x,y,s,a,()=>{
  rect(-35,-195,70,354,Y,5);rect(6,-192,29,351,O)
  rect(-35,-235,70,59,R,13);rect(-36,-187,72,41,G)
  shape('M-35 159 H35 L0 246Z','#f4be8a');shape('M-13 214 H13 L0 246Z',K)
 })
}
// No customization or menu claims. Three illustrative lunches differ in shape and texture.
function choiceMeal(x,y,j){
 if(j===0)return lunch(x,y,.668,-.13)
 group(x,y,.69,j===1?-.14:.13,()=>{
  oval(7,14,239,239,K);oval(0,0,238,238,C);ring(0,0,211,G,5)
  if(j===1){
   oval(0,0,193,193,'#ac2912')
   for(let n=0;n<51;n++){
    const r=156*Math.sqrt(n/51),a=n*2.39
    group(r*cos(a),r*sin(a),1,n*1.7,()=>{
     rect(-39,-17,78,34,n%3?Y:O,11)
     oval(28,0,8,14,'#b84415');rect(-33,-9,45,5,'#ffec92',3)
    })
   }
   for(let n=0;n<19;n++)oval(147*cos(n*2.23),114*sin(n*3.1),9,4,C,n)
   tomato(-121,34,.76,.1);tomato(52,-113,.72,.3)
   leaf(0,0,1.44,.75,G);leaf(0,0,1.26,-1.15,T);leaf(0,0,1.12,-2.67,G)
  }else{
   oval(0,0,193,193,'#328857')
   for(let n=0;n<54;n++)oval(150*cos(n*4.28),102*sin(n*2.47),5+n%5,5,L,n)
   line('M-122 64 C-221 -78 66 -222 139 -58 C201 98 -34 203 -96 54 C-141 -57 39 -114 70 -25 C93 37 10 69 -17 11',C,19)
   for(const [x,y,a] of [[-67,-85,.38],[77,27,.81],[-55,74,-.41],[12,127,.23],[116,-58,-.16]])
    group(x,y,1,a,()=>{rect(-32,-32,62,62,B,8);rect(-32,-38,58,57,Y,8);rect(-22,-29,36,36,'#ffda78',4)})
   leaf(21,-47,1.04,.23,G);leaf(21,-47,.88,-.75,L)
  }
 })
}
function carousel(b,i){
 const bg=[L,R,P,G][i],fg=[G,C,G,C][i]
 paper(fg,bg);tag(b,fg)
 const head=[b.hook,subtitle(b,null,1),subtitle(b,null,2),words(b,'Alle an einem Tisch.','Together at one table.')][i]
 fit(head,54,208,970,225,fg,121)
 if(i===0){
  oval(543,886,333,37,'#a8cd5d')
  group(529,655,1,-.08,()=>{
   for(let j=0;j<5;j++)group(0,-50,1,(j-2)*.28,()=>{
    rect(-149,-230,298,423,[P,C,Y,C,P][j],8)
    line('M-123 -189 H104 M-123 -161 H56 M-123 -136 H83',G,8)
   })
   receipt(0,-27,1.04,0,0)
   rect(-270,82,540,146,K,32);rect(-270,72,540,132,G,32)
   rect(-175,84,350,18,K,9)
   for(let i=0;i<5;i++)rect(-209+i*59,131,45,38,C,8)
   oval(195,147,22,22,R)
   pencil(285,-108,.83,.5)
  })
  for(let i=0;i<3;i++)group(211-i*44,436+i*58,1,-.3-i*.45,()=>rect(-5,-52,11,69,G,6))
  sparkle(880,755,.92,G)
 }
 if(i===1){
  for(let j=0;j<6;j++)group(420+50*j,681,1,(j-2.5)*.49,()=>{
   rect(-121,-259,242,446,j%2?P:Y,6)
   for(let k=0;k<8;k++)rect(-94,-212+32*k,110+55*sin(k),11,B,6)
  })
  receipt(438,676,1.28,-.24,1)
  group(763,722,1,.22,()=>{
   rect(-147,-130,294,260,L)
   for(let i=0;i<4;i++)ring(0,-4,20+i*15,'#af2670',9)
   line('M-80 -79 L86 75 M-83 75 L84 -77',R,17)
  })
  pencil(875,501,.87,.45)
  sparkle(144,482,.7,C)
 }
 if(i===2){
  for(let j=0;j<3;j++){
   const x=202+j*337,y=610+(j===1?-27:56)
   oval(x,y+128,144,26,'#ce6387')
   choiceMeal(x,y,j)
   group(x,y-194,1,(j-1)*.14,()=>{
    oval(0,0,42,42,G);line('M-20 1 L-3 17 21 -14',L,9)
   })
  }
  sparkle(356,411,.72,C);sparkle(708,392,.6,C)
 }
 if(i===3){
  oval(540,845,629,462,P)
  lunch(163,690,.78,-.34,2);lunch(893,690,.78,1.6,1)
  fork(340,560,.87,-.37);fork(758,569,.89,.41)
  receipt(540,594,.87,.06,2)
  lunch(535,883,.77,.33)
  sparkle(748,413,.72,C);sparkle(313,430,.47,C)
  rect(0,905,1080,180,G)
  squareCTA(b,false,true,true)
 }
 if(i!==3){
  type(words(b,['Die Liste wächst.','Und wächst.','Die Liste hat frei.'],['The list grows.','And grows.','The list clocks out.'])[i],59,1011,42,fg,650,'left')
  arrow(790,996,fg)
 }
 type('0'+(i+1)+'  /  04',1020,1011,35,fg,170,'right')
}
