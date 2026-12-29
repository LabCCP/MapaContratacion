// Informe en PDF de una consulta del buscador. Se arma en el navegador con lo que ya está en pantalla; no se envía nada a ningún servidor.
// Uso: informePDF({doc, nombre, fecha, filtro, red}), con red = SVG de la red como texto.
{
const VERDE=[27,67,50],CLARO=[107,180,66],TINTA=[16,35,26],GRIS=[77,95,85],ZONA=[238,245,238],LINEA=[211,226,214],ALERTA=[176,42,48];
const MAXF=150; // filas por tabla: con más, el archivo se vuelve inmanejable
const script=src=>new Promise((ok,mal)=>{const s=document.createElement('script');s.src=src;s.onload=ok;s.onerror=()=>{s.remove();mal(new Error('no cargó '+src))};document.head.appendChild(s)});
let libs;
const cargar=()=>libs||(libs=script('lib/jspdf.umd.min.js').then(()=>script('lib/jspdf.plugin.autotable.min.js')).catch(e=>{libs=null;throw e}));
const imagen=src=>new Promise((ok,mal)=>{const i=new Image();i.onload=()=>ok(i);i.onerror=()=>mal(new Error('no cargó la imagen'));i.src=src});
// las letras estándar del PDF solo cubren el alfabeto latino occidental
const limpio=s=>String(s??'').normalize('NFC').replace(/[‘’‚′]/g,"'").replace(/[“”„″]/g,'"').replace(/[‐-―−]/g,'-').replace(/…/g,'...').replace(/•/g,'·').replace(/[\u00a0\u2000-\u200a\u202f]/g,' ').replace(/[\u200b-\u200f\u00ad\ufeff]/g,'')
 .replace(/[^\n\x20-\x7e\u00a1-\u00ff]/g,c=>{const b=c.normalize('NFD').replace(/[\u0300-\u036f]/g,'');return /^[\x20-\x7e]+$/.test(b)?b:/\s/.test(c)?' ':'?'});
// Las cédulas de personas naturales no van en el PDF; el NIT de las empresas sí.
const esNit=d=>/^[89]\d{8}$/.test(d),OCULTO='[documento omitido]';
let CED=new Set();
const digitos=t=>t.replace(/\D/g,'').replace(/^0+/,'');
const sinCed=t=>String(t??'').replace(/(^|\n)Doc\. [\d.]+/g,'$1')
 .replace(/(\bc\.? ?c\.?|c[ée]dula[^\d\n]{0,40}|identificad[oa][^\d\n]{0,40})([^\d\n]{0,8})(\d[\d.,]{4,}\d)/gi,(m,a,b,n)=>esNit(digitos(n).slice(0,9))&&digitos(n).length>8&&digitos(n).length<11?m:a+b+OCULTO)
 .replace(/(\$ ?)?\d[\d.,]{3,}\d/g,(m,peso)=>{const n=digitos(m);return !peso&&(CED.has(n)||CED.has(n.slice(0,-1))&&n.length>6)?OCULTO:m});
// texto de un elemento, con saltos de línea donde la página los muestra
function texto(n){let o='';n.childNodes.forEach(c=>{
 if(c.nodeType===3)o+=c.nodeValue.replace(/\s+/g,' ');
 else if(c.nodeType===1){if(c.tagName==='BR'){o+='\n';return}
  if(c.matches('button,.ced')||(c.matches('a')&&/^(Ver red|Buscar este nombre|expediente|Ver pestaña)$/.test(c.textContent.trim())))return;
  const t=texto(c);o+=c.matches('div,p')?'\n'+t+'\n':c.matches('.tag')?'['+t+']':t}});
 return sinCed(limpio(o).replace(/ *· *(?=\n|$)/g,'').replace(/[ \t]*\n[ \t]*/g,'\n').replace(/\n+/g,'\n').replace(/ {2,}/g,' ').trim()).replace(/\n+/g,'\n').trim()}
const enlace=td=>{const a=[...td.querySelectorAll('a')].find(a=>/^https:\/\//.test(a.getAttribute('href')||''));return a?a.href:''};
// si no caben todas, primero las filas con alerta; siempre en el orden de la página
function recorta(filas){if(filas.length<=MAXF)return filas;const s=new Set(filas.filter(f=>f.al).slice(0,MAXF));for(const f of filas){if(s.size>=MAXF)break;s.add(f)}return filas.filter(f=>s.has(f))}
const leeTabla=t=>({cab:[...t.querySelectorAll('thead th')].map(texto),filas:[...t.querySelectorAll('tbody tr')].map(tr=>({al:tr.classList.contains('flag'),c:[...tr.cells].map(td=>({t:texto(td),u:enlace(td),v:![...td.querySelectorAll('a')].some(a=>a.textContent.trim()==='expediente'),n:td.classList.contains('n'),al:td.classList.contains('al')||!!td.querySelector('.al')}))}))});

window.informePDF=async function({doc,nombre,fecha,filtro,red}){
 // todo lo que se lee de la página se toma aquí, de una vez, por si se inicia otra consulta mientras se arma
 CED=new Set([doc,...[...document.querySelectorAll('#out a[data-d]')].map(a=>a.dataset.d)].filter(d=>!esNit(d)));
 const natural=!esNit(doc);nombre=sinCed(nombre);
 const ficha=[...document.querySelectorAll('#ficha > p')].slice(1).filter(p=>p.id!=='pdfm'&&!p.querySelector('.badge')).map(p=>({t:texto(p),al:p.classList.contains('al'),b:/^\s*<b>[^<]*:<\/b>/.test(p.innerHTML)})).filter(p=>p.t);
 const sellos=[...document.querySelectorAll('#ficha .badge')].map(b=>({t:texto(b),al:b.classList.contains('al')}));
 const cifras=[...document.querySelectorAll('#kp .kpi')].map(k=>({v:texto(k.querySelector('b')),l:texto(k.querySelector('span')),al:k.classList.contains('al')}));
 const partes=[],vacias=[];
 [...document.querySelector('#src').children].forEach(e=>{
  if(e.matches('h2'))partes.push({h:texto(e)});
  else if(e.matches('p'))partes.push({p:texto(e),al:e.classList.contains('al')});
  else if(e.id==='cxb'){const t=e.querySelector('table');if(t)partes.push({t:'Conexiones'+(filtro?': '+limpio(filtro.n)+` (${filtro.k.toLocaleString('es-CO')})`:''),total:filtro?filtro.k:0,nota:texto(e.querySelector(':scope > p')).replace(/^Se muestran 300 filas; el CSV trae todas\. /,''),...leeTabla(t)});else partes.push({p:texto(e)})}
  else if(e.matches('details')){const s=texto(e.querySelector('summary')),t=e.querySelector('table');if(!t){vacias.push(s.replace(/ \(0\)$/,''));return}
   const n=e.querySelector(':scope > p.mut');partes.push({t:s,total:+(/\(([\d.]+)\)$/.exec(s)||[0,'0'])[1].replace(/\./g,''),nota:n&&!/^Se muestran 500 filas/.test(n.textContent)?texto(n):'',...leeTabla(t)})}});
 const pie=[...document.querySelectorAll('footer p')].map(texto);
 const liga=location.origin+location.pathname+(natural?(/^Sin nombre/.test(nombre)?'':'#q='+encodeURIComponent(nombre)):'#d='+doc);

 await cargar();
 const [sim,tex,dib]=await Promise.all([imagen('labccp-simbolo.png'),imagen('labccp-texto.png'),red?imagen('data:image/svg+xml;charset=utf-8,'+encodeURIComponent(red)):null]);
 const P=new window.jspdf.jsPDF({unit:'mm',format:'letter',compress:true});
 const W=P.internal.pageSize.getWidth(),H=P.internal.pageSize.getHeight(),M=14,A=W-2*M,TOPE=24,FIN=H-19;
 const cuando=fecha.toLocaleString('es-CO',{timeZone:'America/Bogota',day:'numeric',month:'long',year:'numeric',hour:'numeric',minute:'2-digit'});
 P.setProperties({title:limpio('Informe de consulta: '+nombre+(natural?'':' ('+doc+')')),author:'LabCCP',subject:'Buscador de redes de contratación pública',creator:'LabCCP'});P.setLanguage('es-CO');
 let y=0;
 const color=c=>P.setTextColor(...c);
 const letra=(t,b)=>{P.setFont('helvetica',b?'bold':'normal');P.setFontSize(t)};
 const cabe=h=>{if(y+h>FIN){P.addPage();y=TOPE}};
 const parrafo=(t,{s=9,b=false,c=TINTA,x=M,w=A,d=2}={})=>{const lh=s*0.45;letra(s,b);P.splitTextToSize(limpio(t),w).forEach(l=>{cabe(lh);letra(s,b);color(c);P.text(l,x,y+lh*0.8);y+=lh});y+=d};

 // portada
 P.setFillColor(...VERDE);P.rect(0,0,W,30,'F');P.setFillColor(...CLARO);P.rect(0,30,W,1.2,'F');
 P.addImage(sim,'PNG',M,8,14.6,14);P.addImage(tex,'PNG',M+18,10,30.7,10);
 P.setTextColor(255,255,255);letra(13,true);P.text('Informe de consulta',W-M,14,{align:'right'});letra(8.5);P.text('Buscador de redes de contratación pública',W-M,19.5,{align:'right'});
 y=39;
 parrafo(nombre,{s:17,b:true,c:VERDE,d:1});
 parrafo(`${natural?'':'NIT '+doc+' · '}Consulta hecha el ${cuando} (hora de Colombia)`,{c:GRIS,d:natural?.5:3});
 if(natural)parrafo('La consulta se hizo por número de documento. Se omite aquí por protección de datos: otra persona puede tener el mismo nombre.',{s:8,c:GRIS,d:3});
 {const t='Una coincidencia es una alerta para verificar, no una prueba de irregularidad. Este informe se generó de forma automática con datos abiertos oficiales: no es un certificado, un concepto jurídico ni una acusación del LabCCP. Los homónimos y los errores de digitación son frecuentes; antes de afirmar algo, verifica en el expediente, RUES y SIGEP.';
  letra(8.5);const L=P.splitTextToSize(t,A-9),h=L.length*3.9+5;P.setFillColor(...ZONA);P.rect(M,y,A,h,'F');P.setFillColor(...CLARO);P.rect(M,y,1.4,h,'F');color(TINTA);P.text(L,M+5,y+5.2,{lineHeightFactor:1.3});y+=h+4}
 // sellos
 {let x=M;letra(8,true);sellos.forEach(s=>{const w=P.getTextWidth(s.t)+5;if(x+w>W-M&&x>M){x=M;y+=7}P.setDrawColor(...(s.al?ALERTA:VERDE));P.setLineWidth(.3);P.roundedRect(x,y,w,5.4,1,1,'S');color(s.al?ALERTA:VERDE);P.text(s.t,x+2.5,y+3.8);x+=w+2});if(sellos.length)y+=9}
 if(sellos.some(s=>/^Sin alertas/.test(s.t)))parrafo('Que no aparezcan alertas solo significa que estas fuentes no las registran. No reemplaza los certificados de antecedentes de Procuraduría, Contraloría, Policía ni el RUES.',{s:8.5,c:GRIS});
 ficha.forEach(p=>{if(/^Coincidencia por documento\./.test(p.t))return;const c=p.al?ALERTA:TINTA,i=p.b?p.t.indexOf(':'):-1;
  if(i>0){parrafo(p.t.slice(0,i+1),{b:true,c,d:.3});parrafo(p.t.slice(i+1).trim(),{c})}else parrafo(p.t,{c})});
 // cifras
 if(cifras.length){const n=4,w=(A-(n-1)*3)/n,h=15;y+=1;cifras.forEach((k,i)=>{const col=i%n;if(!col){if(i)y+=h+3;cabe(h)}const x=M+col*(w+3);P.setFillColor(...ZONA);P.rect(x,y,w,h,'F');color(k.al?ALERTA:VERDE);let s=12;letra(s,true);while(s>7&&P.getTextWidth(k.v)>w-5){s-=.5;letra(s,true)}P.text(k.v,x+2.5,y+5.8);color(GRIS);letra(7);P.text(P.splitTextToSize(k.l,w-5).slice(0,2),x+2.5,y+9.8,{lineHeightFactor:1.15})});y+=h+6}
 // red
 if(dib){const cw=1800,ch=Math.round(cw*dib.height/dib.width),cv=document.createElement('canvas');cv.width=cw;cv.height=ch;const g=cv.getContext('2d');g.fillStyle='#fff';g.fillRect(0,0,cw,ch);g.drawImage(dib,0,0,cw,ch);
  // si queda buen espacio en la página, se reduce un poco para no dejarla a medias
  const libre=FIN-y-28;let h=A*ch/cw;if(libre>=80)h=Math.min(h,libre);else cabe(h+28);const w=h*cw/ch;titulo('Red de relaciones');P.addImage(cv.toDataURL('image/png'),'PNG',M+(A-w)/2,y,w,h,undefined,'FAST');P.setDrawColor(...LINEA);P.setLineWidth(.2);P.rect(M,y,A,h,'S');y+=h+4;
  const LG=[['Consultado','#10231a'],['Sociedad vinculada','#1B4332'],['Socio de consorcio recurrente','#e08a12'],['Funcionario o contratista que se repite','#2f7fc1'],['Campaña','#8a5cc2'],['Congresista o equipo de UTL','#0b8a83'],['Entidad contratante','#4d5f55'],['Con alerta','#b02a30']];
  let x=M;letra(7.5);LG.forEach(([t,c])=>{const w=P.getTextWidth(t)+8;if(x+w>W-M){x=M;y+=4.2}P.setFillColor(c);P.circle(x+1.2,y-1,1.1,'F');color(GRIS);P.text(t,x+3.4,y);x+=w});y+=6}
 function titulo(t,reserva=24){cabe(reserva);y+=2;letra(13,true);color(VERDE);P.text(limpio(t),M,y+4.5);y+=6.5;P.setDrawColor(...CLARO);P.setLineWidth(.6);P.line(M,y,M+18,y);y+=4}
 // tablas
 partes.forEach((s,i)=>{
  if(s.h){const sig=partes[i+1];if(sig&&!sig.h)titulo(s.h,sig.t?62:24);return}
  if(s.p){parrafo(s.p,{s:8.5,c:s.al?ALERTA:GRIS});return}
  const F=recorta(s.filas),tot=Math.max(s.total,s.filas.length);
  cabe(48);parrafo(s.t,{s:10,b:true,d:.5});if(s.nota)parrafo(s.nota,{s:7.5,c:GRIS,d:1});
  if(F.length<tot)parrafo(`Este PDF muestra ${F.length} de ${tot.toLocaleString('es-CO')} filas${s.filas.some(f=>f.al)?', con prioridad para las que tienen alerta':''}. La lista completa se ve o se descarga en la página.`,{s:7.5,b:true,c:GRIS,d:1});
  const num=s.cab.map((_,k)=>F.some(f=>f.c[k]&&f.c[k].n)),st={};
  // las columnas numéricas y las de textos cortos no se parten
  num.forEach((v,k)=>{{letra(7);const w=Math.max(...F.map(f=>f.c[k]?Math.max(0,...f.c[k].t.split('\n').map(l=>P.getTextWidth(l))):0));if(w&&w<(v?30:17))st[k]={minCellWidth:w+3.2}}});
  {const k=s.cab.indexOf('Cómo se conecta');if(k>=0)st[k]={minCellWidth:40}}
  P.autoTable({startY:y,margin:{left:M,right:M,top:TOPE,bottom:H-FIN},head:[s.cab],body:F.map(f=>f.c.map(c=>c.t)),columnStyles:st,rowPageBreak:'avoid',
   styles:{font:'helvetica',fontSize:7,cellPadding:1.4,textColor:TINTA,lineColor:LINEA,lineWidth:{bottom:.15},overflow:'linebreak',valign:'top'},headStyles:{fillColor:VERDE,textColor:255,fontStyle:'bold'},alternateRowStyles:{fillColor:[249,251,249]},
   didParseCell:h=>{if(h.section!=='body')return;const f=F[h.row.index],c=f.c[h.column.index];if(f.al)h.cell.styles.fillColor=[253,240,240];if(c&&c.al)h.cell.styles.textColor=ALERTA;if(c&&c.u&&!c.v)h.cell.text.push('Ver expediente')},
   didDrawCell:h=>{if(h.section!=='body')return;const c=F[h.row.index].c[h.column.index];if(c&&c.u){P.link(h.cell.x,h.cell.y,h.cell.width,h.cell.height,{url:c.u})}}});
  y=P.lastAutoTable.finalY+6});
 if(vacias.length)parrafo('Sin registros en: '+vacias.join('; ')+'.',{s:8.5,c:GRIS});
 // notas
 titulo('Cómo leer este informe');
 pie.forEach(t=>parrafo(t.replace(/^Cómo leer esta página\. /,'').replace(/ Esta página no guarda ni envía a terceros.*$/,''),{s:8,c:GRIS}));
 parrafo('Por protección de datos personales, este PDF omite las cédulas de las personas naturales. Las empresas y entidades conservan su NIT.',{s:8,c:GRIS});
 parrafo('Los datos corresponden al momento de la consulta y pueden cambiar o corregirse después. Consulta la versión vigente en:',{s:8,b:true,d:.3});
 cabe(5);letra(8);color([47,127,193]);P.textWithLink(liga,M,y+3,{url:liga});y+=6;
 // encabezado y pie de cada página
 const n=P.getNumberOfPages();
 for(let i=1;i<=n;i++){P.setPage(i);
  if(i>1){P.setFillColor(...VERDE);P.rect(0,0,W,14,'F');P.setFillColor(...CLARO);P.rect(0,14,W,.7,'F');P.addImage(sim,'PNG',M,3.5,7.3,7);P.addImage(tex,'PNG',M+9.3,4.6,15.3,5);P.setTextColor(255,255,255);letra(8);P.text(P.splitTextToSize(limpio(nombre),A-60)[0]+(natural?'':' · '+doc),W-M,8.4,{align:'right'})}
  P.setDrawColor(...LINEA);P.setLineWidth(.2);P.line(M,H-14,W-M,H-14);letra(7);color(GRIS);P.text('Una coincidencia es una alerta para verificar, no una prueba. Fuente: datos abiertos oficiales. Consulta: '+cuando,M,H-10);P.text(`Página ${i} de ${n}`,W-M,H-10,{align:'right'})}
 const dia=fecha.toLocaleDateString('en-CA',{timeZone:'America/Bogota'});
 const id=natural?nombre.normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/[^a-z]+/g,'-').replace(/^-|-$/g,'').slice(0,60):doc;
 P.save(`informe_labccp_${id}_${dia}.pdf`);
};
}
