const $ = (id) => document.getElementById(id);
const canvas = $("globe"),
  hud = $("hud"),
  c = hud.getContext("2d");
const gl = canvas.getContext("webgl2", { alpha: false, antialias: false });
if (!gl) {
  $("hint").textContent = "WebGL 2 is required for the Moon view.";
  throw Error("WebGL2 unavailable");
}
const program = gl.createProgram();
function shader(kind, source) {
  const s = gl.createShader(kind);
  gl.shaderSource(s, "#version 300 es\nprecision highp float;\n" + source);
  gl.compileShader(s);
  if (!gl.getShaderParameter(s, gl.COMPILE_STATUS))
    throw Error(gl.getShaderInfoLog(s));
  gl.attachShader(program, s);
}
shader(
  gl.VERTEX_SHADER,
  `
void main(){
  gl_Position=vec4(gl_VertexID==1?3.:-1.,gl_VertexID==2?3.:-1.,0.,1.);
}`,
);
shader(
  gl.FRAGMENT_SHADER,
  `
uniform vec2 res,shift;
uniform float span,alpha;
uniform vec3 eye,east,north,pos,x,y,z;
uniform bool pan;
uniform sampler2D lunar,dem,scan;
out vec4 color;
const float PI=3.14159265;
vec2 uv(vec3 p){return vec2(0.5+atan(p.y,p.x)/(2.*PI),0.5-asin(clamp(p.z,-1.,1.))/PI);}
float heightAt(vec2 st){return 1727.4+20.4*textureLod(dem,st,0.).r;}
void main(){
 vec2 s=(gl_FragCoord.xy-res*.5)*span/res.y;
 float r2=dot(s,s);
 color=vec4(.022,.032,.043,1.);
 if(r2>1748.*1748.)return;
 vec3 q=s.x*east+s.y*north;
 float r=1737.4;
 vec3 p;
 for(int i=0;i<4;i++){
  p=q+eye*sqrt(max(0.,r*r-r2));
  r=heightAt(uv(normalize(p)));
 }
 if(r*r<r2)return;
 vec3 n=normalize(p);
 vec2 st=uv(n),u=vec2(1./8192.,0.),v=vec2(0.,1./4096.);
 float dx=(heightAt(st+u)-heightAt(st-u))/max(0.15,2.665*length(n.xy));
 float dy=(heightAt(st+v)-heightAt(st-v))/2.665;
 vec3 e=normalize(vec3(-n.y,n.x,0.));
 vec3 surface=normalize(n-1.8*dx*e+1.8*dy*cross(n,e));
 float light=dot(surface,normalize(eye-.85*east+.45*north));
 float grey=texture(lunar,st).r;
 float lum=(.15+.85*grey)*(.24+.84*max(light,0.));
 color=vec4(vec3(.94,.98,1.04)*lum,1.);
 vec3 b=p-pos;
 float d=-dot(z,b);
 if(alpha<=0. || d<1. || dot(n,b)>=0.)return;
 vec2 t=pan?vec2(-atan(dot(y,b),d)/1.88496,-dot(x,b)/length(vec2(d,dot(y,b)))/.188)
           :vec2(-dot(x,b),dot(y,b))/(1.5*d);
 t+=.5-shift;
 if(min(t.x,t.y)<0.||max(t.x,t.y)>1.)return;
 vec2 lookup=pan?(vec2(22.,27.)+t*vec2(3572.,357.))/vec2(3740.,404.):t;
 float data=texture(scan,lookup).r;
 color.rgb=mix(color.rgb,vec3(data),alpha);
 vec2 edge=min(t,1.-t);
 if(min(edge.x/max(0.000001,fwidth(t.x)),edge.y/max(.000001,fwidth(t.y)))<1.2)
    color.rgb=mix(color.rgb,vec3(1.,.7,.31),.8);
}`,
);
gl.linkProgram(program);
if (!gl.getProgramParameter(program, gl.LINK_STATUS))
  throw Error(gl.getProgramInfoLog(program));
gl.useProgram(program);
const loc = (name) => gl.getUniformLocation(program, name);
const textures = ["lunar", "dem", "scan"].map((name, i) => {
  const tex = gl.createTexture();
  gl.uniform1i(loc(name), i);
  gl.activeTexture(gl.TEXTURE0 + i);
  gl.bindTexture(gl.TEXTURE_2D, tex);
  gl.texImage2D(
    gl.TEXTURE_2D,
    0,
    gl.RGBA,
    1,
    1,
    0,
    gl.RGBA,
    gl.UNSIGNED_BYTE,
    new Uint8Array(4),
  );
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
  gl.texParameteri(
    gl.TEXTURE_2D,
    gl.TEXTURE_WRAP_S,
    i === 2 ? gl.CLAMP_TO_EDGE : gl.REPEAT,
  );
  return tex;
});
function upload(i, img) {
  gl.activeTexture(gl.TEXTURE0 + i);
  gl.bindTexture(gl.TEXTURE_2D, textures[i]);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, img);
  gl.generateMipmap(gl.TEXTURE_2D);
}
const rad = 180 / Math.PI;
const coord = (v) => [Math.atan2(v[1], v[0]), Math.asin(v[2])];
const label = ([a, b]) =>
  Math.abs(b * rad).toFixed(2) +
  "°" +
  (b > 0 ? "N" : "S") +
  "  " +
  Math.abs(a * rad).toFixed(2) +
  "°" +
  (a > 0 ? "E" : "W");
const dot = (v, w) => v.reduce((s, x, i) => s + x * w[i], 0);
const unit = (v) => v.map((x) => x / Math.hypot(...v));
let lon = 0,
  lat = 0,
  span = 250,
  frame,
  items = [],
  pass = [],
  maps = 0,
  loaded = false,
  show = true,
  marks = true,
  align = true,
  hold = false,
  mode = "focus",
  drag;
let request = 0;
function draw() {
  if (!request) request = requestAnimationFrame(paint);
}
function paint() {
  request = 0;
  const w = canvas.width,
    h = canvas.height,
    cosine = Math.cos(lat),
    sine = Math.sin(lat);
  const east = [-Math.sin(lon), Math.cos(lon), 0],
    eye = [cosine * Math.cos(lon), cosine * Math.sin(lon), sine],
    north = [-sine * Math.cos(lon), -sine * Math.sin(lon), cosine];
  const pan = frame.camera === "P";
  const offsets = align && frame.status === "matched" ? frame.shift : [0, 0];
  gl.uniform2f(
    loc("shift"),
    offsets[0] / (pan ? 480 : 220),
    offsets[1] / (pan ? 56 : 220),
  );
  gl.uniform2f(loc("res"), w, h);
  gl.uniform1f(loc("span"), span);
  gl.uniform1i(loc("pan"), pan);
  gl.uniform1f(
    loc("alpha"),
    loaded && maps === 2 && show && !hold && frame.axes
      ? +$("opacity").value / 100
      : 0,
  );
  for (const [k, v] of Object.entries({
    eye,
    east,
    north,
    pos: frame.pos,
    x: frame.axes?.[0],
    y: frame.axes?.[1],
    z: frame.axes?.[2],
  }))
    if (v) gl.uniform3fv(loc(k), v);
  gl.drawArrays(gl.TRIANGLES, 0, 3);
  c.clearRect(0, 0, w, h);
  const original = mode === "original" || !frame.axes;
  $("hint").textContent = !loaded
    ? frame.status === "missing"
      ? "Preview unavailable"
      : "Loading scan…"
    : maps < 2
      ? "Loading lunar terrain…"
      : "";
  $("scale").textContent = original
    ? "Original scan"
    : Math.round(span) + " km vertical field";
  $("coords").textContent = original ? frame.id : label([lon, lat]);
  if (original && loaded) {
    c.fillStyle = "#080d12";
    c.fillRect(0, 0, w, h);
    const img = $("picture"),
      scale = Math.min(w / img.naturalWidth, h / img.naturalHeight) * 0.88;
    const sw = img.naturalWidth * scale,
      sh = img.naturalHeight * scale;
    c.drawImage(img, (w - sw) / 2, (h - sh) / 2, sw, sh);
  } else if (marks && frame.axes && !hold) {
    const project = (p) => [
      w / 2 + (dot(east, p) * h) / span,
      h / 2 - (dot(north, p) * h) / span,
    ];
    c.lineWidth = 1.6;
    c.strokeStyle = "#73e3edb0";
    c.setLineDash([5, 5]);
    c.beginPath();
    let last;
    for (const f of pass) {
      const p = f.pos;
      if (dot(p, eye) < 0) {
        last = null;
        continue;
      }
      const xy = project(p);
      if (last && Math.hypot(...last.map((v, i) => p[i] - v)) < 100)
        c.lineTo(...xy);
      else c.moveTo(...xy);
      last = p;
    }
    c.stroke();
    c.setLineDash([]);
    if (dot(frame.pos, eye) > 0) {
      const [x, y] = project(frame.pos);
      c.beginPath();
      c.arc(x, y, 5, 0, Math.PI * 2);
      c.strokeStyle = "#041019";
      c.lineWidth = 3;
      c.stroke();
      c.fillStyle = "#80edf4";
      c.fill();
    }
  }
}
function resize() {
  const d = Math.min(devicePixelRatio, 1.6);
  canvas.width = hud.width = Math.round(canvas.clientWidth * d);
  canvas.height = hud.height = Math.round(canvas.clientHeight * d);
  gl.viewport(0, 0, canvas.width, canvas.height);
  draw();
}
function setView(id) {
  mode = id;
  if (frame.center) [lon, lat] = coord(frame.center);
  const aspect = canvas.clientWidth / canvas.clientHeight;
  span =
    (id === "globeView"
      ? 4100
      : id === "wide"
        ? 1050
        : frame.camera === "P"
          ? 505
          : Math.max(225, frame.alt * 2.25)) * Math.max(1, 1 / aspect);
  for (const b of ["focus", "wide", "globeView", "original"])
    $(b).classList.toggle("on", b === id);
  draw();
}
function photo(id, src) {
  if (id !== frame.id) return;
  const img = $("picture");
  img.onload = () => {
    if (id === frame.id) {
      upload(2, img);
      loaded = true;
      draw();
    }
  };
  img.src = src;
}
function select(index) {
  frame = items[(index + items.length) % items.length];
  pass = catalog.filter((f) => f.rev === frame.rev && f.pos && f.vector);
  $("frame").value = frame.id;
  $("counter").textContent =
    (frame.camera === "P" ? "Panoramic" : "Mapping") +
    "   ·   " +
    (items.indexOf(frame) + 1) +
    " of " +
    items.length;
  $("name").textContent = frame.id;
  $("time").textContent = frame.get;
  $("orbit").textContent =
    frame.rev +
    (frame.rev !== frame.sourceRev ? " / archive " + frame.sourceRev : "");
  $("point").textContent = frame.center ? label(coord(frame.center)) : "—";
  $("alt").textContent = frame.alt ? frame.alt.toFixed(1) + " km" : "—";
  $("status").textContent =
    {
      matched: "Terrain match",
      candidate: "Tentative placement",
      unplaced: "Scan only",
      missing: "Preview missing",
    }[frame.status] +
    (frame.axes ? "  ·  " + frame.score.toFixed(2) + " correlation" : "");
  $("notice").textContent = !frame.axes
    ? "No reliable camera geometry."
    : frame.camera === "P"
      ? "Approximate sweep geometry. Check the edges against terrain."
      : frame.status === "matched"
        ? "The terrain match supplies a small image shift."
        : "Archive camera geometry only. Check terrain before use.";
  if (frame.recovery)
    $("notice").textContent =
      "Estimated pose from " + frame.recovery + ". Check against terrain.";
  else if (!frame.vector) $("notice").textContent += " Flight vector flagged.";
  $("source").href =
    "https://data.lroc.im-ldi.com/apollo/view?camera=" +
    frame.camera +
    "&image_name=" +
    frame.id;
  $("fit").disabled = frame.status !== "matched";
  $("fit").classList.toggle("on", align && frame.status === "matched");
  loaded = false;
  $("picture").removeAttribute("src");
  const script = document.createElement("script");
  script.src = "images/" + frame.id + ".js";
  script.onload = () => script.remove();
  script.onerror = () => {
    script.remove();
    $("hint").textContent = "Image file unavailable";
  };
  document.body.append(script);
  setView(mode);
}
function filter(id) {
  const list = catalog.filter(
    (f) =>
      (!$("rev").value || f.rev === +$("rev").value) &&
      (!$("cam").value || f.camera === $("cam").value),
  );
  if (!list.length) {
    $("cam").value = "";
    filter(id);
    return;
  }
  items = list;
  $("frame").replaceChildren(
    ...items.map((f) => new Option(f.id + " · " + f.get.slice(0, 9), f.id)),
  );
  select(
    Math.max(
      0,
      items.findIndex((f) => f.id === id),
    ),
  );
}
function find() {
  const value = $("query")
    .value.trim()
    .toUpperCase()
    .replace(/^AS15-/, "");
  const match = catalog.find((f) => f.id.endsWith("-" + value));
  if (!match) {
    $("notice").textContent = "No matching exposure in the state tables.";
    return;
  }
  $("cam").value = "";
  $("rev").value = match.rev;
  filter(match.id);
}
$("rev").add(new Option("All passes", ""));
for (const r of new Set(catalog.map((f) => f.rev)))
  $("rev").add(new Option("Rev " + r, r));
$("rev").value = "27";
$("frame").onchange = () => select($("frame").selectedIndex);
$("rev").onchange = $("cam").onchange = () => filter(frame.id);
$("find").onclick = find;
$("query").onkeydown = (e) => {
  if (e.key === "Enter") find();
};
$("prev").onclick = () => select(items.indexOf(frame) - 1);
$("next").onclick = () => select(items.indexOf(frame) + 1);
for (const b of ["focus", "wide", "globeView", "original"])
  $(b).onclick = () => setView(b);
$("opacity").oninput = () => {
  $("percent").textContent = $("opacity").value + "%";
  draw();
};
$("toggle").onclick = () => {
  show = !show;
  $("toggle").classList.toggle("on", show);
  draw();
};
$("marks").onclick = () => {
  marks = !marks;
  $("marks").classList.toggle("on", marks);
  draw();
};
$("fit").onclick = () => {
  align = !align;
  $("fit").classList.toggle("on", align);
  draw();
};
onkeydown = (e) => {
  if (e.target.matches("input,select")) return;
  if (e.code === "Space") {
    e.preventDefault();
    hold = true;
    draw();
  }
  if (e.key === "ArrowLeft") $("prev").click();
  if (e.key === "ArrowRight") $("next").click();
};
onkeyup = (e) => {
  if (e.code === "Space") {
    hold = false;
    draw();
  }
};
onblur = () => {
  drag = null;
  hold = false;
  draw();
};
canvas.onpointerdown = (e) => {
  drag = [e.clientX, e.clientY];
  canvas.setPointerCapture(e.pointerId);
};
canvas.onpointermove = (e) => {
  if (!drag) return;
  const k = span / canvas.clientHeight / 1737;
  lon -= ((e.clientX - drag[0]) * k) / Math.max(0.06, Math.cos(lat));
  lat = Math.max(-1.56, Math.min(1.56, lat + (e.clientY - drag[1]) * k));
  drag = [e.clientX, e.clientY];
  draw();
};
canvas.onpointerup = canvas.onpointercancel = () => (drag = null);
canvas.onwheel = (e) => {
  e.preventDefault();
  span = Math.max(14, Math.min(9500, span * Math.exp(e.deltaY * 0.001)));
  draw();
};
for (const [i, url] of [colorSource, heightSource].entries()) {
  const img = new Image();
  img.onload = () => {
    upload(i, img);
    maps++;
    draw();
  };
  img.src = url;
}
onresize = resize;
filter("AS15-M-1000");
$("opacity").oninput();
resize();
