// Cuts the Screenplay recording into scenes, joins them with the two cards, and adds captions and
// the voice. How to run it: README.md in this folder.
//   node join.cjs <film folder> <cards folder> <voice folder> <out.mp4>
const fs = require('fs');
const path = require('path');
const { execFileSync } = require('child_process');

const [film, cards, voice, out] = process.argv.slice(2).map((p) => path.resolve(p));
const repo = path.resolve(__dirname, '..', '..');
const work = path.join(film, 'join');
fs.mkdirSync(work, { recursive: true });
fs.mkdirSync(path.dirname(out), { recursive: true });
const ffmpeg = (args, cwd) => execFileSync('ffmpeg', ['-v', 'error', '-y', ...args], { cwd, stdio: 'inherit' });

// ---- step times and element boxes from the recording -----------------------------------------
const takeDir = path.join(film, '.screenplay', 'takes', 'app');
const take = JSON.parse(fs.readFileSync(path.join(takeDir, 'take.json')));
const pieces = JSON.parse(fs.readFileSync(path.join(takeDir, 'plan-pieces.json')));
const toVideo = (s) => {
  const p = pieces.find((x) => s >= x.s0 && s <= x.s1);
  if (!p) throw new Error(`no video time for ${s}`);
  return p.o0 + ((s - p.s0) / (p.s1 - p.s0 || 1)) * (p.o1 - p.o0);
};
const step = (kind, n) => take.steps.filter((s) => s.kind === kind)[n]; // the n-th step of a kind
const start = (s) => toVideo(s.start);
const end = (s) => toVideo(s.end);
const act = (s) => toVideo(s.actionAt);

const run = step('click', 0);
const yes = take.steps.filter((s) => s.kind === 'click').slice(1, 7);
const send = step('click', 7);
const redoYes = take.steps.filter((s) => s.kind === 'click').slice(8, 14);
const redoSend = step('click', 14);
const ask = step('type', 0);
const chat = step('type', 1);
// The zoomTo before each chart only scrolls to it, so the cursor can move off before the next one.
const [windCard, answer, , oddChart, redoCard, , chart] = [0, 1, 2, 3, 4, 5, 6].map((n) => step('zoomTo', n));

// ---- the scenes ------------------------------------------------------------------------------
// The app is filmed at 2.5 pixels per CSS pixel. A close-up cuts out one card (never through its
// text) and centres it on the page colour.
const PX = 2.5;
const PAGE = '0xf8f9fb';
const full = 'scale=1920:900:flags=lanczos';
const even = (n) => 2 * Math.round(n / 2);
const fitBox = (box, pad) => {
  const x = Math.round((box.x - pad) * PX);
  const y = Math.max(0, Math.round((box.y - pad) * PX));
  const w = Math.round((box.width + 2 * pad) * PX);
  const h = Math.min(1500 - y, Math.round((box.height + 2 * pad) * PX));
  const k = Math.min(1.1, 1920 / w, 900 / h);
  return { x, y, w, h, sw: even(w * k), sh: even(h * k), k };
};
const card = (box, pad = 12, fill = PAGE) => {
  const c = fitBox(box, pad);
  return `crop=${c.w}:${c.h}:${c.x}:${c.y},scale=${c.sw}:${c.sh}:flags=lanczos,` +
    `pad=1920:900:(ow-iw)/2:(oh-ih)/2:${fill}`;
};
// Where a point of the page lands in the video, in a close-up of `box`.
const onVideo = (box, x, y) => {
  const c = fitBox(box, 12);
  return [(1920 - c.sw) / 2 + (x * PX - c.x) * c.k, (900 - c.sh) / 2 + (y * PX - c.y) * c.k].map(Math.round);
};

// A red rounded frame with a few words over it, drawn like the captions (ASS vector drawing).
const RED = '&H1C1CB9&';
const frame = ([x0, y0], [x1, y1], words) => {
  const r = 14;
  const path = `m ${x0 + r} ${y0} l ${x1 - r} ${y0} b ${x1} ${y0} ${x1} ${y0} ${x1} ${y0 + r} ` +
    `l ${x1} ${y1 - r} b ${x1} ${y1} ${x1} ${y1} ${x1 - r} ${y1} l ${x0 + r} ${y1} ` +
    `b ${x0} ${y1} ${x0} ${y1} ${x0} ${y1 - r} l ${x0} ${y0 + r} b ${x0} ${y0} ${x0} ${y0} ${x0 + r} ${y0}`;
  return [
    `{\\an7\\pos(0,0)\\bord4\\1a&HFF&\\3c${RED}\\p1}${path}`,
    `{\\an2\\pos(${Math.round((x0 + x1) / 2)},${y0 - 12})\\fs72\\b1\\c${RED}}${words}`,
  ];
};
const app = (from, to, speed = 1, view = full) => ({ from, to, speed, view });
const fit = (from, to, seconds, view) => app(from, to, (to - from) / seconds, view); // sped up to fit
const hold = (z, seconds, fill) => app(act(z) + 0.2, act(z) + 0.2 + seconds, 1, card(z.box, 12, fill));
// Chart 3 of the first cleaning, the evidence: ten days far to the right. The frame's corners are
// measured inside the chart's card; it stays clear of the counts above and the labels below.
const oddPlot = { x: oddChart.box.x, y: oddChart.box.y + 68, width: oddChart.box.width, height: 412 };
const inCard = (x, y) => onVideo(oddPlot, oddChart.box.x + x, oddChart.box.y + y);
const oddDays = frame(inCard(284, 363), inCard(646, 394), '10 odd days');

// Chart 1 of the second cleaning: the plot with its title and values, without the card's frame.
const plot = { x: chart.box.x, y: chart.box.y + 68, width: chart.box.width, height: 392 };

// Typing in the chat, close up: the whole chat column down to the two downloads, so nothing is cut
// when the box grows to a second line.
const side = redoCard.box; // the redo card spans the chat column
const chatBox = { x: side.x - 18, y: chat.box.y - 95, width: side.width + 36, height: 310 };
// The last frame stays a moment, so the whole message can be read.
const chatTyping = { ...fit(act(chat), toVideo(chat.actionEnd) + 0.1, 2, card(chatBox, 0)), freeze: 0.8 };

// The full page just before an answer's close-up: it shows the "Saved replies from ..." line.
const page = (n, seconds) => {
  const to = end(step('pause', n));
  return app(to - seconds, to);
};

// The script table: the six scene rows, and the two the user added to scene 5 (times end in "+").
const lines = fs.readFileSync(path.join(repo, 'docs', 'tasks', 'video-draft.md'), 'utf8')
  .split(/\r?\n/).map((l) => l.match(/^\| \d:\d\d(?: \+)? \|.*\| "(.*)" \|/)).filter(Boolean).map((m) => m[1]);
if (lines.length !== 8) throw new Error('expected the eight lines in video-draft.md');
const [line1, line2, line3, line4, evidence, missed, rain, line6] = lines;
const sentences = (l) => l.match(/.+?\.(?=\s|$)/g).map((s) => s.trim());
const [s3a, s3b] = sentences(line3); // "...below zero." / "Nothing changes until I say yes."

// Each voice part: which file, the cut inside it (a pause between two sentences), the caption,
// and the second of its scene at which it starts. The voice is never sped up.
const scenes = [
  { name: '1-chart', still: 'opening-chart.png', seconds: 5.1,
    voice: [{ file: '01', text: line1, at: 0.3 }] },
  { name: '2-ask', parts: [
    app(end(step('pause', 0)) - 1.2, start(ask)),
    fit(start(ask), end(step('press', 0)), 2.8),
    app(act(run) - 1, act(run) + 0.05),
  ], voice: [{ file: '02', text: line2, at: 1.6 }] },
  { name: '3-approve', parts: [
    hold(windCard, 4.2),
    fit(start(yes[0]), end(yes[1]), 2),
    fit(start(yes[2]), end(send), 2.6),
  ], voice: [
    { file: '03', to: 3.43, text: s3a, at: 0.3 },
    { file: '03', from: 3.43, text: s3b, at: 4.8 },
  ] },
  { name: '4-answer', parts: [page(3, 1.8), hold(answer, 3.6)], voice: [{ file: '04', text: line4, at: 0.4 }] },
  { name: '5-again', parts: [
    { ...hold({ ...oddChart, box: oddPlot }, 6.6), marks: oddDays },
    chatTyping,
    hold(redoCard, 2.4, 'white'),
    fit(start(redoYes[0]), end(redoSend), 1.6),
    page(5, 1.8),
    hold({ ...chart, box: plot }, 4.2),
  ], voice: [
    { file: '08', text: evidence, at: 0.3 },
    // One caption for both halves; the voice is split at its pause.
    { file: '09', to: 1.3, text: missed, at: 7 },
    { file: '09', from: 1.3, text: missed, at: 10.8 },
    { file: '07', text: rain, at: 15.3 },
  ] },
  { name: '6-proof', still: 'end-card.png', seconds: 4.4,
    voice: [{ file: '06', text: line6, at: 0.5 }] },
];

// ---- cut the parts (kept lossless until the one final encode) --------------------------------
const BAND = '0x191c1d'; // the caption band under every scene
const lossless = ['-r', '30', '-c:v', 'libx264', '-preset', 'veryfast', '-qp', '0', '-pix_fmt', 'yuv420p'];
const length = (f) => Number(execFileSync('ffprobe',
  ['-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', f]).toString());
const list = [];
let clock = 0;
for (const scene of scenes) {
  scene.start = clock;
  const files = [];
  if (scene.still) {
    const f = path.join(work, `${scene.name}.mp4`);
    ffmpeg(['-loop', '1', '-framerate', '30', '-i', path.join(cards, scene.still), '-t', String(scene.seconds),
      '-vf', `drawbox=x=0:y=900:w=1920:h=180:color=${BAND}:t=fill,setsar=1`, ...lossless, f]);
    files.push(f);
  } else {
    scene.parts.forEach((p, i) => {
      const f = path.join(work, `${scene.name}-${i}.mp4`);
      ffmpeg(['-i', path.join(film, 'app.mp4'), '-vf',
        `trim=${p.from.toFixed(3)}:${p.to.toFixed(3)},setpts=(PTS-STARTPTS)/${p.speed},fps=30,` +
        `${p.view},pad=1920:1080:0:0:${BAND},setsar=1` +
        (p.freeze ? `,tpad=stop_mode=clone:stop_duration=${p.freeze}` : ''), '-an', ...lossless, f]);
      const before = files.reduce((sum, done) => sum + length(done), 0);
      p.at = { from: clock + before, to: clock + before + length(f) };
      files.push(f);
    });
  }
  clock += files.reduce((sum, f) => sum + length(f), 0);
  scene.end = clock;
  list.push(...files);
}
fs.writeFileSync(path.join(work, 'list.txt'), list.map((f) => `file '${path.basename(f)}'`).join('\n'));
ffmpeg(['-f', 'concat', '-safe', '0', '-i', 'list.txt', '-c', 'copy', 'silent.mp4'], work);

// ---- captions and voice ----------------------------------------------------------------------
const stamp = (t) => `0:${String(Math.floor(t / 60)).padStart(2, '0')}:${(t % 60).toFixed(2).padStart(5, '0')}`;
const events = [];
const sounds = [];
for (const scene of scenes) {
  scene.voice.forEach((v, i) => {
    // A caption stays until the next one of its scene, the first from the scene's first frame.
    const from = i === 0 ? scene.start : scene.start + v.at;
    const to = i + 1 < scene.voice.length ? scene.start + scene.voice[i + 1].at : scene.end;
    events.push(`Dialogue: 0,${stamp(from)},${stamp(to - 0.01)},Line,,0,0,0,,${v.text}`);
    const file = path.join(voice, `${v.file}.wav`);
    const cut = (v.to ?? length(file)) - (v.from ?? 0);
    if (v.at + cut > scene.end - scene.start) throw new Error(`voice ${v.file} runs past ${scene.name}`);
    sounds.push({ file, from: v.from ?? 0, cut, at: scene.start + v.at, scene: scene.name });
  });
}
for (const p of scenes.flatMap((s) => s.parts ?? []).filter((q) => q.marks)) {
  for (const mark of p.marks) events.push(`Dialogue: 1,${stamp(p.at.from)},${stamp(p.at.to - 0.01)},Line,,0,0,0,,${mark}`);
}
fs.writeFileSync(path.join(work, 'captions.ass'), `[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Line,Geist,64,&H00FBF9F8,&H00FBF9F8,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,5,90,90,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
${events.map((e) => e.replace(/^(Dialogue: 0,.*,,0,0,0,,)/, '$1{\\pos(960,990)}')).join('\n')}
`);
fs.mkdirSync(path.join(work, 'fonts'), { recursive: true });
fs.copyFileSync(path.join(repo, 'app', 'static', 'Geist.ttf'), path.join(work, 'fonts', 'Geist.ttf'));

const inputs = sounds.flatMap((s) => ['-ss', String(s.from), '-t', String(s.cut), '-i', s.file]);
const mix = sounds.map((s, i) => `[${i + 1}:a]adelay=${Math.round(s.at * 1000)}:all=1[a${i}]`).join(';') +
  `;${sounds.map((_, i) => `[a${i}]`).join('')}amix=inputs=${sounds.length}:normalize=0,` +
  `apad,loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000[a]`;
ffmpeg(['-i', 'silent.mp4', ...inputs, '-filter_complex',
  `[0:v]ass=captions.ass:fontsdir=fonts[v];${mix}`, '-map', '[v]', '-map', '[a]',
  '-t', clock.toFixed(3), '-c:v', 'libx264', '-preset', 'slow', '-crf', '21', '-maxrate', '1100k', '-bufsize', '4400k',
  '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '96k', '-movflags', '+faststart', out], work);

for (const s of scenes) console.log(s.name, s.start.toFixed(2), '-', s.end.toFixed(2));
for (const s of sounds) console.log('voice', path.basename(s.file), s.at.toFixed(2), '-', (s.at + s.cut).toFixed(2), s.scene);
console.log(out, (fs.statSync(out).size / 1e6).toFixed(1), 'MB');
