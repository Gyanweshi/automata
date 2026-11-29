// Original four-second loop: a pixel character lifts a glowing orb in a tiny studio.
// Copy this file into workspace/<project>/motion/<run>/ and replace the scene.
globalThis.PIXEL_SCENE = {
  config: { originY: 22, shadowX: 1.3, shadowY: -.12 },
  groundColor(x, y, ix, iy) {
    const edge = Math.max(Math.abs(x) / 8.5, Math.abs(y) / 6);
    if (edge > 1 || (edge > .88 && hash(ix, iy) < (edge - .88) / .12)) return 0;
    const tone = 205 + Math.floor(noise(x * .6, y * .6) * 14);
    return rgb(tone + 13, tone + 5, tone - 12);
  },
  bake() {
    const wood = [154, 106, 67];
    box(-5, -3, 0, -4.6, 1.5, 2.7, wood);
    box(-7, -3, 2.7, -4.6, 1.5, 3, wood);
    box(-6.7, -2.5, 3, -5.6, -1.5, 4.1, [68, 112, 109]);
    box(-6.6, -.9, 3, -5.3, .3, 3.35, [186, 78, 61]);
    box(2.8, -3.5, 0, 4, -2.3, 1, [168, 94, 62]);
    growTree(3.4, -2.9, .78, 160, 19);
    castShadow(-5.5, -1, 3, 1.2);
  },
  draw(t) {
    const phase = 2 * Math.PI * t / 4;
    // Periodic poses: frame at t=4 equals frame at t=0. End frame is exclusive.
    const lift = .5 - .5 * Math.cos(phase);
    const palette = {
      shirt: [51, 98, 126], stripe: [224, 219, 194], legs: [54, 49, 66],
      hair: [51, 35, 29], skin: [207, 155, 117],
    };
    drawLeaves(0); // Fixed foliage keeps this short loop exactly periodic.
    figure(.5, .3, .3, {
      armR: 1.2 + lift * 1.3, armL: -.2, crouch: .12 * (1 - lift),
    }, palette, dynamicAdd);
    const z = 3.5 + lift * 1.2;
    sphere(1.7, .8, z, .48, [232, 168, 53], 'gloss');
    castShadow(1.7, .8, z, .48);
  },
};
