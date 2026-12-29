// Triple Threat - browser solve code. Use each block separately.

// ---------------------------------------------------------------------------
// STAGE 1 - Buggy Racing
// Paste into the DevTools console on the race page, then press R and drive.
// Drops only the 3000 ms popup timer that resets checkpoint to 0. The game
// runs in an iframe with its own window, so every frame is visited.
// ---------------------------------------------------------------------------
(function patch(w){try{if(w.location.pathname.includes('racing')){const real=w.setTimeout;w.setTimeout=(fn,ms,...a)=>{if(ms===3000&&String(fn).includes('bestCheckpoint')){console.log('CHECKPOINT KEPT, go finish');return 0}return real.call(w,fn,ms,...a)};console.log('patched:',w.location.href)}for(let i=0;i<w.length;i++)patch(w[i])}catch(e){console.log('skipped a frame:',e.message)}})(window);

// ---------------------------------------------------------------------------
// STAGE 2 - Ravi Follows
// Not for the console: pursuer, player and guardNode are module variables.
// Paste the line below as the condition of a breakpoint on line 62,
// function interact(), then press E in the game. It ends in false, so the
// game never pauses. Follow the arrow, press E near Ravi and ask:
// What about NEET?
// ---------------------------------------------------------------------------
(pursuer.update=()=>false, pursuer.reset=()=>pursuer.hide(), pursuer.hide(), window.arrowOn||(window.arrowOn=true, ((P,C,T)=>{const d=document.createElement('div');d.style.cssText='position:fixed;top:40%;right:20px;z-index:99999;font:bold 26px monospace;color:lime;background:#000;padding:10px';document.body.append(d);setInterval(()=>{const x=T.x-P.x,z=T.z-P.z,y=C.rotation.y,f=-x*Math.sin(y)-z*Math.cos(y),r=x*Math.cos(y)-z*Math.sin(y);d.textContent='↑↗→↘↓↙←↖'[(Math.round(Math.atan2(r,f)/(Math.PI/4))+8)%8]+' '+Math.hypot(x,z).toFixed(1)+'m  height '+(T.y-P.y).toFixed(1)},200)})(player,camera,interactionPoint(world,guardNode))), notify('Arrow on'), false)
