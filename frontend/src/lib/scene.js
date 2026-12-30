// The drawn person on the dashboard, shown until this tab has checked a real video.
// It is only an illustration and is labelled as one. No score is ever based on it.
const cl = (x, a, b) => Math.max(a, Math.min(b, x));

function createScene() {
const env=t=>Math.max(0,.3+.8*Math.sin(t*8.3)+.45*Math.sin(t*13.7+1))*cl((Math.sin(t*1.55+.7)+.62)*5,.02,1)*.72;
const mk=(w,h)=>{const c=document.createElement('canvas');c.width=w;c.height=h;return c};
const room=mk(480,270);{const g=room.getContext('2d');g.scale(.75,.75);let q=g.createLinearGradient(0,0,640,120);q.addColorStop(0,'#d9d2c4');q.addColorStop(1,'#8f8a80');g.fillStyle=q;g.fillRect(0,0,640,360);g.filter='blur(5px)';
 g.fillStyle='#f7fbff';g.fillRect(28,-10,150,215);g.fillStyle='#b9c4c9';for(let y=0;y<205;y+=17)g.fillRect(28,y,150,4);g.fillStyle='#efe9dd';g.fillRect(20,-10,9,225);g.fillRect(177,-10,9,225);g.fillRect(16,205,176,11);
 g.fillStyle='#5b4433';g.fillRect(452,92,190,10);g.fillRect(452,196,190,10);[['#7d2e2b',462,34],['#29445c',480,26],['#c1a363',496,38],['#3e5a48',514,30],['#ddd4c3',532,40],['#7a4a2c',552,28],['#2f3336',590,36]].forEach(([c,x,h])=>{g.fillStyle=c;g.fillRect(x,92-h*1.7,15,h*1.7);g.fillRect(x+12,196-h*1.5,14,h*1.5)});
 g.fillStyle='#a5623d';g.fillRect(596,162,34,34);g.fillStyle='#4a6b41';for(let i=0;i<9;i++){g.beginPath();g.ellipse(613+Math.sin(i*2.1)*20,146-i*4,20,7,i,0,7);g.fill()}
 g.filter='none';q=g.createRadialGradient(100,100,10,100,100,420);q.addColorStop(0,'#fff6');q.addColorStop(1,'#0000');g.fillStyle=q;g.fillRect(0,0,640,360)}
const grain=mk(240,135);{const g=grain.getContext('2d'),d=g.createImageData(240,135);for(let i=0;i<d.data.length;i+=4){const v=Math.random()*255;d.data[i]=d.data[i+1]=d.data[i+2]=v;d.data[i+3]=26}g.putImageData(d,0,0)}
const small=mk(480,270);
const sway=t=>[320+Math.sin(t*.7)*7+Math.sin(t*1.9)*2,152+Math.sin(t*1.1)*2.5-env(t)*1.5,Math.sin(t*.55)*.035];
function scene(out,W,H,t){const g=small.getContext('2d');g.setTransform(1,0,0,1,0,0);g.drawImage(room,0,0);g.setTransform(.75,0,0,.75,0,0);const[X,Y,R]=sway(t),m=env(t),blink=(t+.4)%3.7<.13?.1:1,E=(x,y,a,b,f,r=0)=>{g.fillStyle=f;g.beginPath();g.ellipse(x,y,a,b,r,0,7);g.fill()},soft=(x,y,r,c)=>{const q=g.createRadialGradient(x,y,0,x,y,r);q.addColorStop(0,c);q.addColorStop(1,c.slice(0,7)+'00');g.fillStyle=q;g.fillRect(x-r,y-r,r*2,r*2)};
 const bx=320+(X-320)*.45;let q=g.createLinearGradient(bx-170,0,bx+180,0);q.addColorStop(0,'#5a7391');q.addColorStop(.45,'#3c526d');q.addColorStop(1,'#1f2c3c');g.fillStyle=q;
 g.beginPath();g.moveTo(bx-190,370);g.bezierCurveTo(bx-182,292,bx-140,276,bx-74,258);g.quadraticCurveTo(bx-34,248,bx-30,232);g.lineTo(bx+30,232);g.quadraticCurveTo(bx+34,248,bx+74,258);g.bezierCurveTo(bx+140,276,bx+182,292,bx+190,370);g.fill();
 g.strokeStyle='#16202c55';g.lineWidth=5;g.beginPath();g.moveTo(bx-120,370);g.quadraticCurveTo(bx-116,320,bx-126,294);g.moveTo(bx+122,370);g.quadraticCurveTo(bx+116,322,bx+128,294);g.stroke();
 g.save();g.translate(X,Y);g.rotate(R);
 q=g.createLinearGradient(-32,0,34,0);q.addColorStop(0,'#c08a66');q.addColorStop(1,'#7c4f38');g.fillStyle=q;g.beginPath();g.moveTo(-31,46);g.lineTo(-34,104);g.quadraticCurveTo(0,132,34,104);g.lineTo(31,46);g.fill();soft(4,72,44,'#4a2416aa');
 E(-57,6,8,15,'#bd8560');E(57,6,8,15,'#8c5b40');
 const face=()=>{g.beginPath();g.moveTo(-56,-20);g.bezierCurveTo(-60,-82,60,-82,56,-20);g.bezierCurveTo(58,24,48,50+m*3,24,74+m*5);g.quadraticCurveTo(0,90+m*6,-24,74+m*5);g.bezierCurveTo(-48,50+m*3,-58,24,-56,-20)};
 q=g.createRadialGradient(-24,-22,8,-4,4,98);q.addColorStop(0,'#e3b48f');q.addColorStop(.5,'#cf9a74');q.addColorStop(1,'#9a6547');g.fillStyle=q;face();g.fill();
 g.save();face();g.clip();q=g.createLinearGradient(2,0,60,6);q.addColorStop(0,'#5a2c1c00');q.addColorStop(1,'#4a2114a0');g.fillStyle=q;g.fillRect(-70,-90,140,200);
 soft(-22,-8,20,'#7a452f66');soft(22,-8,20,'#6a382566');soft(-32,24,20,'#d9776044');soft(32,24,18,'#b85e4a44');soft(-16,-50,30,'#f6d3b266');
 soft(0,80,46,'#2c1a1499');soft(-46,56,30,'#2c1a1477');soft(46,56,30,'#2c1a1488');soft(0,36,20,'#2c1a1455');
 g.restore();
 for(const s of[-1,1]){g.save();g.translate(s*22,-6);g.save();g.beginPath();g.ellipse(0,0,11,5.6*blink,0,0,7);g.clip();E(0,0,12,7,s<0?'#f2ece5':'#d8cfc7');const gz=Math.sin(t*.9)*1.6;E(gz,0,5,5,'#4b2f20');E(gz,0,2.4,2.4,'#120b08');E(gz-1.7,-1.8,1.3,1.3,'#fff');g.restore();
  g.lineCap='round';g.strokeStyle='#2a1710';g.lineWidth=2.2;g.beginPath();g.ellipse(0,0,11.5,6*blink+.4,0,Math.PI*1.04,Math.PI*1.96);g.stroke();g.strokeStyle='#6b3a2788';g.lineWidth=1.1;g.beginPath();g.ellipse(0,-2,12.5,8.5,0,Math.PI*1.15,Math.PI*1.85);g.stroke();g.beginPath();g.ellipse(0,2,11,7,0,.3,2.8);g.stroke();
  g.fillStyle='#24150f';g.beginPath();g.moveTo(-s*12,-13-m);g.quadraticCurveTo(s*2,-23-m*1.6,s*15,-14-m);g.quadraticCurveTo(s*2,-18.5-m*1.6,-s*12,-13-m);g.fill();g.restore()}
 g.strokeStyle='#7a432c66';g.lineWidth=3;g.beginPath();g.moveTo(5,-8);g.quadraticCurveTo(7,10,11,20);g.stroke();soft(-2,16,9,'#f5cda988');E(-6,25,3.6,1.9,'#5a2a1c');E(6.5,25,3.6,1.9,'#4d2217');g.strokeStyle='#74402b88';g.lineWidth=1.6;g.beginPath();g.moveTo(-12,23);g.quadraticCurveTo(-13,16,-8,15);g.moveTo(12,23);g.quadraticCurveTo(14,16,9,15);g.stroke();
 const o=m*8;E(0,47+o*.3,15-m*2,1.3+o,'#3a1212');if(m>.25){g.fillStyle='#e9e1d8';g.fillRect(-9,45.2-o*.35,18,2.6)}
 g.fillStyle='#a45a4a';g.beginPath();g.moveTo(-17,47);g.quadraticCurveTo(-7,39-o*.55,-2,42-o*.6);g.quadraticCurveTo(0,43-o*.6,2,42-o*.6);g.quadraticCurveTo(7,39-o*.55,17,47);g.quadraticCurveTo(0,45.5-o*.7,-17,47);g.fill();g.fillStyle='#b86b59';g.beginPath();g.moveTo(-17,47);g.quadraticCurveTo(0,49+o*1.5,17,47);g.quadraticCurveTo(0,59+o*1.8,-17,47);g.fill();
 q=g.createLinearGradient(-50,-80,50,-20);q.addColorStop(0,'#4a3429');q.addColorStop(.4,'#241812');q.addColorStop(1,'#120b08');g.fillStyle=q;g.beginPath();g.moveTo(-59,-2);g.bezierCurveTo(-72,-60,-50,-96,0,-98);g.bezierCurveTo(56,-98,72,-56,59,-2);g.quadraticCurveTo(55,-22,50,-36);g.bezierCurveTo(30,-50,10,-44,-14,-56);g.quadraticCurveTo(-34,-52,-49,-34);g.quadraticCurveTo(-55,-20,-59,-2);g.fill();
 g.strokeStyle='#7a5a4633';g.lineWidth=1.4;for(let i=0;i<9;i++){g.beginPath();g.moveTo(-46+i*9,-46-i%3*4);g.quadraticCurveTo(-40+i*9,-78,-18+i*7,-92);g.stroke()}
 g.restore();
 g.fillStyle='#e9edf1';g.beginPath();g.moveTo(bx-33,240);g.lineTo(bx,276);g.lineTo(bx-24,292);g.lineTo(bx-46,250);g.fill();g.fillStyle='#b8c1ca';g.beginPath();g.moveTo(bx+33,240);g.lineTo(bx,276);g.lineTo(bx+24,292);g.lineTo(bx+46,250);g.fill();
 g.setTransform(1,0,0,1,0,0);g.globalAlpha=.5;g.drawImage(grain,(t*997%40)-40,(t*661%30)-30,560,330);g.globalAlpha=1;
 out.imageSmoothingQuality='high';out.drawImage(small,0,0,W,H);}

  function brackets(g, W, t) {
    const [X, Y] = sway(t), k = W / 640, cx = X * k, cy = (Y - 4) * k, a = 74 * k, b = 100 * k, L = 22 * k;
    g.strokeStyle = '#8ff3ff'; g.lineWidth = 1.6 * k; g.shadowColor = '#2fd6e8'; g.shadowBlur = 16;
    for (const [x, y] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) {
      g.beginPath(); g.moveTo(cx + x * (a - L), cy + y * b); g.lineTo(cx + x * a, cy + y * b); g.lineTo(cx + x * a, cy + y * (b - L)); g.stroke();
    }
    const y = cy + Math.sin(t * 1.4) * b * .92, line = g.createLinearGradient(cx - a, 0, cx + a, 0);
    line.addColorStop(0, '#2fd6e800'); line.addColorStop(.5, '#c9fbff'); line.addColorStop(1, '#2fd6e800');
    g.fillStyle = line; g.fillRect(cx - a, y, 2 * a, 2.5); g.shadowBlur = 0;
  }
  return (canvas, seconds) => {
    const g = canvas.getContext('2d'), W = canvas.width, H = canvas.height, t = seconds % 16;
    scene(g, W, H, t);
    g.globalCompositeOperation = 'multiply'; g.fillStyle = '#8fa9ff'; g.fillRect(0, 0, W, H);
    g.globalCompositeOperation = 'source-over';
    brackets(g, W, t);
  };
}

let draw;
export function drawScene(canvas, seconds) {
  draw ||= createScene();
  draw(canvas, seconds);
}
