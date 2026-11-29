// Headless adapter for the unchanged MIT Pixel Plays rasteriser.
// Trusted local scene code only; node:vm is not a security sandbox.
import { readFileSync, writeSync } from 'node:fs';
import vm from 'node:vm';

const [scenePath, countText, fpsText, startText] = process.argv.slice(2);
const count = Number(countText), fps = Number(fpsText), start = Number(startText);
if (!scenePath || !Number.isInteger(count) || count < 1 || !(fps > 0) || !Number.isFinite(start)) {
  throw new Error('Usage: node render.mjs SCENE FRAME_COUNT FPS START_SECONDS');
}
const context = vm.createContext({
  console: { log: (...args) => console.error(...args) },
  document: { getElementById: () => ({
    style: {}, getContext: () => ({
      createImageData: (w, h) => ({ data: new Uint8ClampedArray(w * h * 4) }),
    }),
  }) },
  matchMedia: () => ({ matches: false }),
});
vm.runInContext('globalThis.window = globalThis;', context);
vm.runInContext(readFileSync(scenePath, 'utf8'), context, { filename: scenePath });
vm.runInContext('window.PP_SCENE = PIXEL_SCENE.config || {};', context);
vm.runInContext(readFileSync(new URL('../../third_party/pixel-plays/engine.js', import.meta.url), 'utf8'), context);
vm.runInContext(`
  zb.fill(-1e9);
  pix.fill(rgb(255, 255, 255));
  for (let iy = 0; iy < H; iy++) for (let ix = 0; ix < W; ix++) {
    const g = unproject(ix + .5, iy + .5), i = iy * W + ix;
    const color = PIXEL_SCENE.groundColor(g.x, g.y, ix, iy, i);
    if (!color) continue;
    pix[i] = color; ground[i] = 1;
    zb[i] = (g.x + g.y) / R2 * COS;
  }
  groundZ.set(zb);
  PIXEL_SCENE.bake();
  applyShadows(groundZ);
  bakeOcclusion();
  bakedPix.set(pix); bakedZ.set(zb);
  globalThis.renderFrame = t => {
    pix.set(bakedPix); zb.set(bakedZ);
    shadowMask.fill(0); pendingShadows.length = 0;
    PIXEL_SCENE.draw(t);
    flushShadows(); applyShadows(groundZ); shadeEdges();
    return image.data;
  };
`, context);
for (let frame = 0; frame < count; frame++) {
  const bytes = Buffer.from(context.renderFrame(start + frame / fps));
  let offset = 0;
  while (offset < bytes.length) offset += writeSync(1, bytes, offset, bytes.length - offset);
}
