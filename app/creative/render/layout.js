// Measured, deterministic bilingual composition primitives.
function fit(text,x,y,w,h,fg,size=128,align='left',minimum=54){
 ctx.save()
 ctx.fillStyle=fg;ctx.textAlign=align;ctx.textBaseline='middle'
 for(let fs=size;fs>=minimum;fs-=2){
  ctx.font='700 '+fs+'px Display'
  const lines=[]
  for(const word of text.replace(/(\d) (€|%)/g,'$1\u00a0$2').split(' ')){
   const last=lines.length-1
   if(last>=0&&ctx.measureText(lines[last]+' '+word).width<=w)lines[last]+=' '+word
   else lines.push(word)
  }
  if(lines.length*fs>h||lines.some(l=>ctx.measureText(l).width>w))continue
  if(lines.length===2&&!text.includes(' €')&&!text.includes(' %')){
   const parts=text.split(' ')
   let delta=Infinity
   for(let j=1;j<parts.length;j++){
    const pair=[parts.slice(0,j).join(' '),parts.slice(j).join(' ')],widths=pair.map(s=>ctx.measureText(s).width)
    const gap=Math.abs(widths[0]-widths[1])
    if(gap<delta&&Math.max(...widths)<=w){delta=gap;lines.splice(0,2,...pair)}
   }
  }
  lines.forEach((s,j)=>ctx.fillText(s,x,y+(j-(lines.length-1)/2)*fs-fs*.046))
  const width=Math.max(...lines.map(s=>ctx.measureText(s).width))
  ctx.restore()
  return width
 }
 ctx.restore()
 throw Error('Copy does not fit')
}
const words=(b,de,en)=>b.language==='en-GB'?en:de
const crops=[[0,0,496,1024],[502,0,485,1024],[994,0,542,1024],[0,0,509,1024],[515,0,506,1024],[1027,0,509,1024]]
function photo(i,x,y,w,h,z=1,cx=.5,cy=.5){
 const [sx,sy,sw,sh]=crops[i],s=Math.max(w/sw,h/sh)*z
 ctx.drawImage(photos[Math.floor(i/3)],sx+(sw-w/s)*cx,sy+(sh-h/s)*cy,w/s,h/s,x,y,w,h)
}
function medallion(i,x,y,r){
 ctx.save()
 oval(x+7,y+11,r+11,r+11,K)
 oval(x,y,r+10,r+10,C)
 ctx.beginPath();ctx.arc(x,y,r,0,tau);ctx.clip()
 photo(i,x-r,y-r,2*r,2*r,1.02,.5,i===5?.49:.38)
 ctx.restore()
}
function ribbon(text,x,y,w,fg,bg,angle=0,fs=42){
 group(x,y,1,angle,()=>{
  rect(-w/2,-fs*.93,w,fs*1.86,bg,fs)
  type(text,0,fs*.35,fs,fg,w-fs*1.15)
 })
}
function euro(b,cents){
 return new Intl.NumberFormat(b.language,{style:'currency',currency:'EUR',minimumFractionDigits:cents%100?2:0,
 maximumFractionDigits:2}).format(cents/100)
}
function sums(b){
 const {people:n,rate:r,cents:c}=b
 const p=b.plan.daily[1],q=b.high.daily[1]
 const fmt=v=>new Intl.NumberFormat(b.language).format(v)
 return {p,q,unit:euro(b,c),day:euro(b,p*c),four:euro(b,b.plan.employer),five:euro(b,b.high.employer),
  base:words(b,fmt(n)+' vor Ort  ×  '+r+' % Teilnahme',fmt(n)+' on site  ×  '+r+'% participation'),
  delta:euro(b,b.high.employer-b.plan.employer),
  meals:words(b,p+' Essen',p+(p===1?' meal':' meals')), pct:words(b,' %','%')}
}
function offer(b){
 return words(b,'Mittagessen fürs Büro','Lunch for your office')
}
function squareCTA(b,still,centre=false,dark=false){
 if(!['Büro-Lunch planen','Lunchbudget berechnen'].includes(b.cta_key)){
  const x=still?745:617,w=still?559:504
  const width=fit(offer(b),54,981,still?374:276,117,dark?C:G,still?46:52,'left',42)
  if(x-w/2-(54+width)<32)throw Error('Offer too close to button')
  pill(b.cta,x,983,dark?G:C,dark?L:G,w,102)
 }else if(dark){
  pill(b.cta,512,982,G,L,540,93)
 }else pill(b.cta,still&&!centre?345:540,984,C,G,575,104)
}
function budgetPoster(b){
 const a=sums(b)
 rect(0,0,1080,1080,P);tag(b,G)
 fit(b.hook,57,222,974,252,G,126)
 ribbon(words(b,'Beispiel für einen Dienstag','Example for one Tuesday'),306,416,501,C,G,0,35)
 type(a.base,58,526,41,G,562,'left')
 fit(a.day,49,645,588,192,G,195,'left',48)
 type(words(b,'Arbeitgeberzuschuss','Employer contribution'),57,793,47,G,554,'left')
 type(a.meals+'  ×  '+a.unit+'  =  '+a.day,58,867,42,G,566,'left')
 lunch(956,673,1.22,-.34)
 sparkle(624,437,.76,C);sparkle(720,358,.48,C)
 group(787,900,1,-.22,()=>{
  burst(0,0,125,17,L,.87)
  type('1 ×',0,-2,68,G,149);type(words(b,'Dienstag','Tuesday'),0,42,36,G,170)
 })
 pill(b.cta,316,979,G,C,523,101)
}
function subtitle(b,line,n){
 const en=b.language==='en-GB'
 const choices={
  resignation:[['Ein Brief. Keine Briefmarke.','One letter. No stamp.'],['Dein Pausenbrot kündigt.','Your sandwich quits.'],['Zeit für etwas Neues.','Time for a change.'],['Ab in die Mittagspause!','Out for lunch!']],
  chat:[['Gelesen. Keine Antwort.','Read. No replies.'],['Noch jemand da?','Anyone there?'],['Essen ist da!','Lunch is here!'],['Vom Chat an den Tisch.','From chat to table.']],
  orders:[['Die Liste wächst.','The list grows.'],['Doch lieber ohne Zwiebeln!','Wait, no onions!'],['Alle wählen selbst.','Everyone picks their own lunch.'],['Die Liste hat frei.','The list clocks out.']],
  desks:[['Montag ist noch Platz.','Room to spare on Monday.'],['Dienstag rücken wir zusammen.','Tuesday gets crowded.'],['Wer isst mit?','Who’s in for lunch?'],['Vom Sitzplatz zur Portion.','From seats to servings.']],
  tastes:[['Ein Tisch, viele Vorlieben.','One table, many tastes.'],['Mild oder scharf?','Mild or spicy?'],['Jeder wählt selbst.','Everyone chooses.'],['Alle essen zusammen.','Everyone eats together.']],
  return:[['Die Pause ist vorbei.','Lunch is over.'],['Und die Mehrwegschale?','What about the reusable bowl?'],['Wo sammeln wir sie?','Where could we collect it?'],['Bereit für die nächste Runde?','Ready for another round?']],
  expedition:[['Startpunkt Schreibtisch.','Departing from your desk.'],['Mit dem Aufzug zum Gipfel?','Take the lift to the summit?'],['Noch eine Tür …','One more door …'],['Das Ziel? Der Mittagstisch im Büro.','The destination? Lunch at the office.']],
  shift:[['Die Kantine schließt.','The canteen closes.'],['Die Kantine macht zu.','The canteen closes.'],['Jetzt hat die Spätschicht Pause.','Now it’s the late shift’s break.'],['Welche Schicht isst nach Kantinenschluss?','Which shift eats after the canteen closes?']],
  seat:[['Der erste Arbeitstag.','First day on the job.'],['Wohin in der Pause?','Where to sit at lunch?'],['Jacke weg. Stuhl frei.','Coat off. Seat open.'],['Hier ist noch Platz.','There’s room here.']],
  table:[['Zeit für eine Pause.','Time for a break.'],['Was darf es sein?','What are you craving?'],['Jeder wählt selbst.','Everyone chooses.'],['An einem Tisch.','At one table.']]
 }
 if(b.story==='budget'){
  const a=sums(b)
  return [a.base,b.rate+a.pct+'  →  '+a.meals,(b.rate+10)+a.pct+'  →  '+a.q+(en?' meals':' Essen'),
    b.plan.employer===b.high.employer?words(b,'Vier Dienstage. Gleiches Budget.','Four Tuesdays. Same budget.'):
    words(b,a.delta+' mehr an vier Dienstagen',a.delta+' more over four Tuesdays')][n]
 }
 return choices[b.story][n][en?1:0]
}
