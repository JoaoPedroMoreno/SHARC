// Composite the unmodified official CesiumJS credit asset; preserve map pixels.
const fs = require('node:fs');
const path = require('node:path');
const sharp = require('C:/Users/joaop/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/sharp');

async function main() {
  const root = path.resolve(__dirname, '..');
  const input = 'C:/Users/joaop/Downloads/fig_cenario_geografico.png';
  // https://cesium.com/downloads/cesiumjs/releases/1.120/Build/Cesium/Assets/Images/ion-credit.png
  const logo = path.join(root, 'figuras/tcc_geographic_capture/ion-credit-official.png');
  const out = path.join(root, 'figuras/creditos_cesium/fig_cenario_geografico.png');
  const meta = await sharp(input).metadata();
  const mark = await sharp(logo).metadata();
  const left = meta.width - mark.width - 16;
  const top = meta.height - mark.height - 16;
  fs.mkdirSync(path.dirname(out), {recursive: true});
  await sharp(input).composite([{input: logo, left, top}])
    .withMetadata({density: meta.density || 72}).png().toFile(out);
  const original = await sharp(input).removeAlpha().raw().toBuffer();
  const result = await sharp(out).removeAlpha().raw().toBuffer();
  let changed = 0;
  for (let y = 0; y < meta.height; y++) {
    for (let x = 0; x < meta.width; x++) {
      const i = (y * meta.width + x) * 3;
      if (original[i] !== result[i] || original[i+1] !== result[i+1] || original[i+2] !== result[i+2]) {
        if (x < left || x >= left + mark.width || y < top || y >= top + mark.height)
          throw new Error('Pixels changed outside the logo rectangle');
        changed++;
      }
    }
  }
  console.log(JSON.stringify({out, width:meta.width, height:meta.height, left, top,
    changedPixels:changed, outsideLogoUnchanged:true}));
}
main().catch(e => {console.error(e); process.exitCode = 1;});
