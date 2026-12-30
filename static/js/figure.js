/* AI News · lavagna interattiva. Una curva chiusa sul toro, due frequenze.
   Il parametro t è espresso in radianti. La traccia si avvia solo su richiesta. */
(() => {
  "use strict";
  const messages = JSON.parse(document.getElementById("client-i18n")?.textContent || "{}");
  const tr = key => messages[key] || key;
  const language = document.documentElement.lang || "it";
  const { cos, sin, PI } = Math;
  const tau = 2 * PI;
  const motion = matchMedia("(prefers-reduced-motion: reduce)");

  function setup(fig) {
    const canvas = fig.querySelector("canvas");
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    const p = Number(fig.dataset.p);
    const q = Number(fig.dataset.q);
    const range = fig.querySelector("[data-arc]");
    const play = fig.querySelector("[data-trace]");
    const label = fig.querySelector("[data-trace-label]");
    const rotate = fig.querySelector("[data-rotate]");
    const grid = document.createElement("canvas");
    const backdrop = grid.getContext("2d");
    const samples = 120 * Math.max(p, q);
    const yellow = "#ffde67";
    const blue = "#64d7ff";
    const mint = "#74edc8";
    let view = 0.46, progress = 1, frame = 0;
    let width, height, scale, dpr, segments;
    const elevation = .76;

    function project(x, y, z) {
      const along = x * sin(view) + y * cos(view);
      return {
        x: width / 2 + scale * (x * cos(view) - y * sin(view)),
        y: height / 2 - scale * (along * sin(elevation) + z * cos(elevation)),
        depth: z * sin(elevation) - along * cos(elevation)
      };
    }

    function torus(a, b, offset = 0) {
      const radius = 2 + (1 + offset) * cos(b);
      return project(radius * cos(a), radius * sin(a), (1 + offset) * sin(b));
    }
    function knot(t, offset = 0) { return torus(p * t, q * t, offset); }

    function line(c, points, color, weight) {
      c.strokeStyle = color;
      c.lineWidth = weight;
      c.beginPath();
      for (const point of points) c.lineTo(point.x, point.y);
      c.stroke();
    }
    function text(c, str, x, y, color, size) {
      c.font = 'italic ' + size + 'px Georgia, "Times New Roman", serif';
      c.lineWidth = 4;
      c.strokeStyle = "#080a0d";
      c.strokeText(str, x, y);
      c.fillStyle = color;
      c.fillText(str, x, y);
    }
    function dot(c, point, size, color) {
      c.fillStyle = color;
      c.beginPath();
      c.arc(point.x, point.y, size, 0, tau);
      c.fill();
    }

    // Il reticolo e le circonferenze del toro restano fermi durante il tracciamento.
    function drawGrid() {
      const c = backdrop;
      c.clearRect(0, 0, width, height);
      const small = width < 450;
      for (let i = -10; i <= 10; i++) {
        const color = i % 2 ? "#27518149" : "#31629379";
        line(c, [project(i / 2, -6, 0), project(i / 2, 6, 0)], color, .8);
        line(c, [project(-6, i / 2, 0), project(6, i / 2, 0)], color, .8);
      }
      c.globalCompositeOperation = "destination-in";
      const fade = c.createRadialGradient(width/2,height/2,scale*1.1,width/2,height/2,scale*4.45);
      fade.addColorStop(0, "#fff");
      fade.addColorStop(1, "transparent");
      c.fillStyle = fade;
      c.fillRect(0, 0, width, height);
      c.globalCompositeOperation = "source-over";

      // Cerchi meridiani e paralleli. La linea brillante percorre la superficie.
      for (let i = 0; i < 48; i++) {
        const ring = Array.from({length: 61}, (_, j) => torus(i * tau / 48, j * tau / 60));
        line(c, ring, "#4883aa58", .8);
      }
      for (let i = 0; i < 16; i++) {
        const ring = Array.from({length: 145}, (_, j) => torus(j * tau / 144, i * tau / 16));
        line(c, ring, "#4883aa55", .85);
      }
      const origin = project(0, 0, 0);
      function axis(point, name) {
        const dx = point.x - origin.x, dy = point.y - origin.y;
        const norm = Math.hypot(dx, dy);
        const ux = dx / norm, uy = dy / norm;
        const length = Math.min((width*.5 - 24)/Math.abs(ux), (height*.5 - 19)/Math.abs(uy));
        const at = (u, v = 0) => ({x: origin.x+ux*u-uy*v, y: origin.y+uy*u+ux*v});
        line(c, [at(-length),at(length)], "#a6bed58a", 1.1);
        line(c, [at(length-8,3),at(length),at(length-8,-3)], "#b9d1e5", 1.5);
        for (let i = norm; i < length - 10; i += norm) {
          for (const k of [i,-i]) line(c,[at(k, -3),at(k,3)],"#c4d2ecac",1);
        }
        const end = at(length+12);
        text(c, name, end.x-4, end.y+5, "#dce7ed", small ? 15 : 19);
      }
      axis(project(1,0,0), "x");
      axis(project(0,1,0), "y");
      axis(project(0,0,1), "z");
      dot(c,origin,2.4,"#ecf5ff");
    }

    // Dividere in archi brevi consente di disegnare prima i tratti più lontani.
    function makeSegments() {
      const paths = [];
      const stride = 6;
      for (let i = 0; i < samples; i += stride) {
        const t = (i + stride / 2) * tau / samples;
        const depth = knot(t).depth;
        const edges = Array.from({length: 9}, (_, j) =>
          Array.from({length: stride + 1}, (_, k) => knot((i + k) * tau / samples, (j - 4) * .043))
        );
        paths.push({i, depth, edges, color: sin(t*q) > 0 ? mint : blue});
      }
      return paths.sort((a,b) => a.depth - b.depth);
    }

    function draw() {
      if (!segments) return;
      ctx.clearRect(0,0,width,height);
      ctx.drawImage(grid,0,0,width,height);
      const unit = Math.max(.74, scale / 75);
      for (const {i,depth,edges,color} of segments) {
        const remaining = progress * samples - i;
        const active = remaining > 0;
        const near = (depth + 3) / 6;
        ctx.globalAlpha = active ? .96 : .34;
        ctx.lineCap = "butt";
        line(ctx,edges[4],"#080f19",unit*10);
        ctx.lineCap = "round";
        ctx.globalAlpha = active ? .42 + .5 * near : .08;
        for (let j = 0; j < edges.length; j++) {
          line(ctx,edges[j],j < 4 ? "#3889ef" : color, unit * 1.15);
        }
        ctx.globalAlpha = active ? .62 + .38 * near : .29;
        const path = edges[4];
        const part = !active || remaining >= path.length - 1 ? path :
          [...path.slice(0, Math.ceil(remaining)), knot(progress*tau)];
        line(ctx,part,color,unit*4.2);
        line(ctx,part,"#eeffff",unit*1.25);
      }
      ctx.globalAlpha = 1;
      const point = knot(progress * tau);
      const dir = point.x < width*.5 ? -1 : 1;
      const up = point.y > height*.35 ? -1 : 1;
      const size = width < 450 ? 18 : 24;
      const x = Math.max(32, Math.min(width-32, point.x + dir*size*2.35));
      const y = Math.max(22, Math.min(height-12, point.y + up*size*2.75));
      if (progress < 1) {
        const a = progress * tau * p;
        const center = project(2 * cos(a), 2 * sin(a), 0);
        ctx.save();
        ctx.setLineDash([5,4]);
        line(ctx,[project(0,0,0),center],blue,1.8);
        line(ctx,[center,point],mint,1.8);
        ctx.restore();
        dot(ctx,center,3.8,blue);
      }
      ctx.save();
      ctx.shadowBlur = 17;
      ctx.shadowColor = yellow;
      dot(ctx,point,unit*7,yellow);
      ctx.restore();
      dot(ctx,point,unit*3.4,"#fff9d8");
      ctx.strokeStyle = yellow;
      ctx.lineWidth = 1.55;
      const tip = {x:point.x+dir*6, y:point.y+up*10};
      ctx.beginPath();
      ctx.moveTo(x,y + (up < 0 ? 9 : -size));
      ctx.quadraticCurveTo(point.x+dir*size*1.8,point.y+up*size*.8,tip.x,tip.y);
      ctx.stroke();
      line(ctx,[{x:tip.x+dir*8,y:tip.y-up*3},tip,{x:tip.x+dir*4,y:tip.y+up*7}],yellow,1.5);
      text(ctx,"γ(t)",x-size*.8,y,yellow,size);
    }

    function resize() {
      width = canvas.clientWidth;
      height = canvas.clientHeight;
      if (!width || !height) return;
      const t0 = performance.now();
      scale = Math.min(width / 7.45, height / 5.42);
      dpr = Math.min(2.5, Math.max(1.5, window.devicePixelRatio || 1));
      for (const c of [ctx,backdrop]) {
        c.canvas.width = Math.round(width * dpr);
        c.canvas.height = Math.round(height * dpr);
        c.setTransform(dpr,0,0,dpr,0,0);
        c.lineCap = c.lineJoin = "round";
      }
      drawGrid();
      segments = makeSegments();
      draw();
      fig.dataset.renderMs = Math.round(performance.now()-t0);
    }
    function seek(value) {
      progress = Math.min(1, Math.max(0, value));
      range.value = Math.round(progress * 1000);
      range.setAttribute("aria-valuetext", Math.round(progress * 100) + "% della curva");
      draw();
    }
    function pause() {
      cancelAnimationFrame(frame);
      frame = 0;
      play.classList.remove("playing");
      label.textContent = motion.matches ? tr("Passo") : progress > 0 && progress < 1 ? tr("Riprendi") : tr("Traccia");
      play.setAttribute("aria-label", motion.matches ? tr("Avanza di un dodicesimo della curva") :
        progress > 0 && progress < 1 ? tr("Riprendi il tracciamento") : tr("Traccia la curva"));
    }
    range.addEventListener("input", () => { seek(Number(range.value)/1000); pause(); });
    play.addEventListener("click", () => {
      if (frame) { pause(); return; }
      if (progress === 1) seek(0);
      if (motion.matches) { seek(Math.min(12, Math.floor(progress*12 + 1e-6)+1)/12); return; }
      label.textContent = tr("Pausa");
      play.setAttribute("aria-label",tr("Pausa"));
      play.classList.add("playing");
      const start = performance.now()-progress*9500;
      function step(time) {
        seek((time - start)/9500);
        if (progress < 1) frame = requestAnimationFrame(step);
        else pause();
      }
      frame = requestAnimationFrame(step);
    });
    rotate.addEventListener("click", () => { pause(); view += PI/4; resize(); });
    const help = fig.querySelector("[data-explain]");
    const notes = fig.querySelector(".curve-notes");
    help.addEventListener("click", () => {
      notes.hidden = !notes.hidden;
      help.setAttribute("aria-expanded", String(!notes.hidden));
      if (!notes.hidden && progress === 1) { seek(.25); pause(); }
    });
    motion.addEventListener("change", pause);
    document.addEventListener("visibilitychange", () => { if (document.hidden) pause(); });
    fig.hidden = false;
    seek(progress);
    pause();
    new ResizeObserver(resize).observe(canvas);
  }
  document.querySelectorAll("[data-figure]").forEach(setup);
})();
