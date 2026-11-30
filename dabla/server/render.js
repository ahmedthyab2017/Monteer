// دَبْلَة · رندر الفريمات: يفتح scene.html بكروم بدون واجهة ويرسل الفريمات لـ ffmpeg مباشرة
// node render.js project.json out.mp4            → فيديو بدون صوت
// node render.js project.json stills t1 t2 ...   → صور ثابتة للفحص
const path=require('path'),fs=require('fs'),{spawn}=require('child_process');
const MODS=process.env.DABLA_NODE_MODULES||path.join(__dirname,'..','node_modules');
const puppeteer=require(path.join(MODS,'puppeteer-core'));
const CH=process.env.CHROME_PATH||['/usr/bin/chromium','/usr/bin/google-chrome','/usr/bin/chromium-browser'].find(p=>fs.existsSync(p));
(async()=>{
  const [pjPath,out,...ts]=process.argv.slice(2);const pj=JSON.parse(fs.readFileSync(pjPath,'utf8'));
  const b=await puppeteer.launch({executablePath:CH,headless:'new',args:['--no-sandbox','--disable-dev-shm-usage','--allow-file-access-from-files','--force-color-profile=srgb','--font-render-hinting=none']});
  const p=await b.newPage();await p.setViewport({width:1080,height:1920});
  p.on('pageerror',e=>console.error('PAGEERR',e.message));p.on('console',m=>{if(m.type()==='error')console.error('[page]',m.text());});
  await p.goto('file://'+path.resolve(__dirname,'..','web',pj.page||'scene.html'));await p.evaluate(()=>window.ready());
  const total=await p.evaluate(pj=>window.setProject(pj),pj);
  if(out==='stills'){for(const t of ts){const d=await p.evaluate(t=>{draw(t);return shot(.85);},Number(t));fs.writeFileSync(path.join(path.dirname(pjPath),'st_'+t+'.jpg'),Buffer.from(d.split(',')[1],'base64'));}await b.close();return;}
  const N=Math.round(total*30);console.log('TOTAL',total.toFixed(2),'FRAMES',N);
  const ff=spawn('ffmpeg',['-v','error','-f','image2pipe','-framerate','30','-c:v','mjpeg','-i','-','-vf','format=yuv420p','-c:v','libx264','-preset',process.env.X264_PRESET||'veryfast','-crf','19','-r','30','-y',out],{stdio:['pipe','inherit','inherit']});
  for(let i=0;i<N;i++){const d=await p.evaluate(t=>{draw(t);return shot(.9);},i/30);
    if(!ff.stdin.write(Buffer.from(d.split(',')[1],'base64')))await new Promise(r=>ff.stdin.once('drain',r));
    if(i%60===0)console.log('FRAME',i,N);}
  ff.stdin.end();const code=await new Promise(r=>ff.on('close',r));await b.close();if(code)process.exit(code);
})().catch(e=>{console.error(e);process.exit(1);});
