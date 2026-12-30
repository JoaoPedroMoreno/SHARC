/* New publication capture only. Does not edit the NGSO frontend or campaigns.
   Prepare first: python tools/prepare_tcc_pbo_ngso.py
   Then: node tools/capture_tcc_pbo_ngso.cjs
*/
const {chromium} = require('C:/Users/joaop/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const root = path.resolve(__dirname, '..');
const frontend = path.join(root, 'sharc/satellite/ngso/frontend');
const out = path.join(root, 'figuras/tcc_pbo_ngso_capture');
const metadata = JSON.parse(fs.readFileSync(path.join(out, 'metadata.json'), 'utf8'));
const selection = JSON.parse(fs.readFileSync(path.join(out, 'selection.geojson'), 'utf8'));
const payload = path.join(root, 'figuras/tcc_geographic_capture/original_backend_frame.json');

(async () => {
    const server = http.createServer((req, res) => {
        const route = new URL(req.url, 'http://localhost').pathname;
        const target = route === '/api/simulation' ? payload
            : path.resolve(frontend, '.' + (route === '/' ? '/index.html' : decodeURIComponent(route)));
        if (route !== '/api/simulation' && !target.startsWith(frontend + path.sep)) {
            res.writeHead(403).end(); return;
        }
        fs.readFile(target, (err, body) => {
            if (err) {res.writeHead(404).end(); return;}
            const mime = {'.html':'text/html; charset=utf-8','.js':'text/javascript; charset=utf-8','.css':'text/css','.json':'application/json'};
            res.writeHead(200, {'Content-Type':mime[path.extname(target)] || 'application/octet-stream'}).end(body);
        });
    });
    await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
    let browser;
    try {
        browser = await chromium.launch({headless:true, channel:'chrome'});
        const page = await browser.newPage({viewport:{width:1600,height:1000}, deviceScaleFactor:2});
        const errors = [];
        page.on('pageerror', e => { errors.push(String(e)); console.error(String(e)); });
        await page.goto(`http://127.0.0.1:${server.address().port}/?profile=presentation`, {waitUntil:'domcontentloaded',timeout:90000});
        await page.waitForFunction(() => typeof simulation !== 'undefined' && simulation && globalGridCells.size > 0, {}, {timeout:180000});
        await page.addStyleTag({content:`
          html,body{margin:0!important;padding:0!important;width:100vw;height:100vh;overflow:hidden}
          #cesiumContainer{position:absolute!important;inset:0!important;width:100vw!important;height:100vh!important;margin:0!important}
          .hud,.publication-caption,.cell-tooltip,#interferenceLegend,.cesium-viewer-toolbar,.cesium-viewer-fullscreenContainer{display:none!important}
          .capture-label{position:absolute;z-index:5;pointer-events:none;color:white;font:19px Arial;white-space:pre;text-align:center;transform:translate(-50%,-50%);text-shadow:0 1px 4px #10222d,0 0 5px #10222d}
          .measure{font-size:21px;background:rgba(8,25,35,.87);padding:7px 10px;border:1px solid #ffffff88}
        `});
        const layerCounts = await page.evaluate(async ({selection}) => {
            stopPlayback();
            // Display layers only: no original geometry, beam or orbit functions change.
            viewer.entities.values.forEach(entity => {entity.show = false;});
            viewer.scene.globe.enableLighting = false;
            viewer.scene.fog.enabled = false;
            viewer.scene.postProcessStages.fxaa.enabled = true;
            viewer.scene.globe.maximumScreenSpaceError = 1;
            viewer.resolutionScale = 1;
            const source = await Cesium.GeoJsonDataSource.load(selection, {clampToGround:false});
            window.pboPublicationLayer = source;
            await viewer.dataSources.add(source);
            const cellIds = new Set(), eligibleIds = new Set();
            let renderedPolygons = 0;
            for (const entity of source.entities.values) {
                const properties = entity.properties.getValue(viewer.clock.currentTime);
                if (properties.kind === 'cell') {
                    const pbo = properties.backoff_db === 10;
                    const color = Cesium.Color.fromCssColorString(pbo ? '#ffffff' : '#ffc928');
                    entity.polygon.height = 40;
                    entity.polygon.material = color.withAlpha(pbo ? .48 : .18);
                    entity.polygon.outline = true;
                    entity.polygon.outlineColor = color.withAlpha(pbo ? 1 : .75);
                    const key = `${properties.lon},${properties.lat}`;
                    cellIds.add(key);
                    if (pbo) eligibleIds.add(key);
                    renderedPolygons++;
                } else if (properties.kind === 'paraguay') {
                    entity.polygon.height = 70;
                    entity.polygon.material = Cesium.Color.fromCssColorString('#b6c1c5').withAlpha(.25);
                    entity.polygon.outline = true;
                    entity.polygon.outlineColor = Cesium.Color.WHITE;
                } else if (properties.kind === 'band_edge') {
                    entity.polyline.width = 2.5;
                    entity.polyline.material = new Cesium.PolylineDashMaterialProperty({
                        color:Cesium.Color.fromCssColorString('#60d8f7'), dashLength:16});
                } else if (properties.kind === 'country_border') {
                    const positions = entity.polyline.positions.getValue(viewer.clock.currentTime);
                    entity.polyline.positions = positions.map(position => {
                        const point = Cesium.Cartographic.fromCartesian(position);
                        return Cesium.Cartesian3.fromRadians(point.longitude, point.latitude, 250);
                    });
                    entity.polyline.width = 4.5;
                    entity.polyline.material = new Cesium.PolylineOutlineMaterialProperty({
                        color:Cesium.Color.fromCssColorString('#142a35'),
                        outlineColor:Cesium.Color.fromCssColorString('#e3edf3'), outlineWidth:1.1});
                }
            }
            const dots = viewer.scene.primitives.add(new Cesium.PointPrimitiveCollection());
            for (const feature of selection.features.filter(f => f.properties.kind === 'cell')) {
                const p = feature.properties;
                dots.add({position:Cesium.Cartesian3.fromDegrees(p.lon,p.lat,160), pixelSize:3,
                    color:Cesium.Color.fromCssColorString(p.backoff_db === 10 ? '#ffffff':'#ffe59c'),
                    outlineWidth:0, disableDepthTestDistance:Number.POSITIVE_INFINITY});
            }
            viewer.resize(); viewer.scene.requestRender();
            return {cells:cellIds.size,eligible:eligibleIds.size,renderedPolygons,
                originalEntitiesHidden:viewer.entities.values.every(e => !e.show)};
        }, {selection});
        if (layerCounts.cells !== metadata.map_cells || layerCounts.eligible !== metadata.all_pbo_cells)
            throw Error('Rendered geographic selection does not match validated SHARC data: '+JSON.stringify(layerCounts));
        console.log('Geographic layer verified: '+JSON.stringify(layerCounts));

        const views = [
            {name:'regional',width:1600,height:1000,bounds:[-66.5,-30.2,-50.3,-17.7],labels:[
                ['PARAGUAI',-59.2,-23.5],['BRASIL',-56.5,-18.5],['BOLÍVIA',-63.3,-19],['ARGENTINA',-62.8,-27.5]]},
            {name:'detail',width:640,height:640,bounds:[-57.2,-25.8,-53.6,-22.2],labels:[]},
        ];
        const captures = [];
        let anchor, credits;
        for (const view of views) {
            console.log('Capturing '+view.name);
            await page.setViewportSize({width:view.width,height:view.height});
            await page.evaluate(({bounds}) => {
                document.querySelectorAll('.capture-label').forEach(el => el.remove());
                viewer.resize();
                viewer.camera.setView({destination:Cesium.Rectangle.fromDegrees(...bounds),orientation:{heading:0,pitch:-Math.PI/2,roll:0}});
                viewer.scene.requestRender();
            }, view);
            if (view.name === 'detail') {
                // Keep the map attribution once in the full-frame capture.
                await page.addStyleTag({content:'.cesium-viewer-bottom{display:none!important}'});
                await page.evaluate(({measure}) => {
                    const positions = Cesium.Cartesian3.fromDegreesArrayHeights(measure.flatMap(p=>[...p,220]));
                    viewer.entities.add({polyline:{positions,width:3,material:Cesium.Color.WHITE}});
                    for (const p of positions) viewer.entities.add({position:p,point:{pixelSize:6,color:Cesium.Color.WHITE,outlineColor:Cesium.Color.BLACK,outlineWidth:1}});
                    viewer.scene.requestRender();
                }, metadata);
            }
            await page.waitForFunction(() => viewer.scene.globe.tilesLoaded, {}, {timeout:180000});
            await page.waitForTimeout(6500);
            await page.evaluate(({labels,name,measure}) => {
                for (const [label,lon,lat] of labels) {
                    const p = Cesium.SceneTransforms.worldToWindowCoordinates(viewer.scene,Cesium.Cartesian3.fromDegrees(lon,lat));
                    const el = document.createElement('div'); el.className='capture-label'; el.textContent=label;
                    el.style.left=p.x+'px'; el.style.top=p.y+'px'; document.body.appendChild(el);
                }
                if (name === 'detail') {
                    const lon=(measure[0][0]+measure[1][0])/2, lat=(measure[0][1]+measure[1][1])/2;
                    const p=Cesium.SceneTransforms.worldToWindowCoordinates(viewer.scene,Cesium.Cartesian3.fromDegrees(lon,lat));
                    const el=document.createElement('div'); el.className='capture-label measure';
                    el.innerHTML='D<sub>border</sub> = 50 km';
                    el.style.left=(p.x-15)+'px'; el.style.top=(p.y-48)+'px'; document.body.appendChild(el);
                }
            }, {...view,measure:metadata.measure});
            if (view.name === 'regional') {
                anchor = await page.evaluate(() => {
                    const p=Cesium.SceneTransforms.worldToWindowCoordinates(viewer.scene,Cesium.Cartesian3.fromDegrees(-55.4,-24));
                    return {x:p.x,y:p.y,r:72};
                });
                credits = await page.locator('.cesium-viewer-bottom').innerText();
            }
            await page.screenshot({path:path.join(out,`native_${view.name}.png`)});
            captures.push('data:image/png;base64,'+fs.readFileSync(path.join(out,`native_${view.name}.png`)).toString('base64'));
        }
        const tilesLoaded = await page.evaluate(() => viewer.scene.globe.tilesLoaded);
        await page.evaluate(() => viewer.destroy()); await page.close();

        const large={x:1310,y:298,r:265}, small=anchor;
        const dx=large.x-small.x, dy=large.y-small.y, d=Math.hypot(dx,dy);
        const k=(small.r-large.r)/d, h=Math.sqrt(1-k*k);
        const normals=[1,-1].map(sign=>({x:k*dx/d-sign*h*dy/d,y:k*dy/d+sign*h*dx/d}));
        const tangent=(c,n)=>`${c.x+c.r*n.x},${c.y+c.r*n.y}`;
        const tube=[tangent(small,normals[0]),tangent(large,normals[0]),tangent(large,normals[1]),tangent(small,normals[1])].join(' ');
        const layout=await browser.newPage({viewport:{width:1600,height:1000},deviceScaleFactor:2});
        await layout.setContent(`<!doctype html><html lang="pt-BR"><meta charset="utf-8"><style>
          *{box-sizing:border-box}body{margin:0;background:#10252f;color:white;font-family:Arial,sans-serif}
          .main{position:absolute;inset:0;width:1600px;height:1000px}
          .lens{position:absolute;left:1045px;top:33px;width:530px;height:530px;border-radius:50%;overflow:hidden;border:3px solid #e4ecf1;box-shadow:0 0 0 2px #345469;z-index:3}
          .lens img{width:100%;height:100%}
          .connector{position:absolute;inset:0;z-index:2;pointer-events:none}
          .legend{position:absolute;left:1080px;top:590px;width:490px;padding:24px 22px;background:rgba(5,22,32,.93);border:1px solid #b9cdd9;z-index:4;font-size:21px;line-height:1.25}
          .row{display:flex;gap:16px;align-items:center;margin-bottom:16px}.row:last-child{margin-bottom:0}
          .icon{width:30px;flex:0 0 30px;text-align:center}.hex{font-size:37px;line-height:28px}.nominal{color:#ffc928}.pbo{color:white}
          .muted{display:block;font-size:18px;color:#d2e1ea;margin-top:3px}
          .zone{display:block;width:28px;height:22px;background:#b6c1c566;border:1px solid white}
          .dot{display:inline-block;width:6px;height:6px;background:#e7f0f4;border-radius:50%}
          .dash{display:block;border-top:2px dashed #60d8f7;width:29px}
          .border{display:block;border-top:3px solid #142a35;box-shadow:0 -1px #e3edf3,0 1px #e3edf3;width:29px}
        </style><img class="main" src="${captures[0]}">
        <svg class="connector" width="1600" height="1000">
          <defs><mask id="outside"><rect width="1600" height="1000" fill="white"/><circle cx="${small.x}" cy="${small.y}" r="${small.r}" fill="black"/></mask></defs>
          <polygon points="${tube}" fill="#d9e7ef" fill-opacity=".08" mask="url(#outside)"/>
          ${normals.map(n=>`<polyline points="${tangent(small,n)} ${tangent(large,n)}" fill="none" stroke="#e5edf2" stroke-width="1.8"/>`).join('')}
          <circle cx="${small.x}" cy="${small.y}" r="${small.r}" fill="none" stroke="#edf3f7" stroke-width="2"/>
        </svg>
        <div class="lens"><img src="${captures[1]}"></div>
        <aside class="legend">
          <div class="row"><span class="icon"><i class="zone"></i></span><div>Paraguai<span class="muted">Sem atendimento DC-MSS-IMT</span></div></div>
          <div class="row"><span class="icon hex nominal">&#x2B21;</span><div>Sem PBO: 0 dB<span class="muted">Potência nominal: 42,8 dBm</span></div></div>
          <div class="row"><span class="icon hex pbo">&#x2B21;</span><div>Elegível ao PBO: 10 dB<span class="muted">Potência reduzida: 32,8 dBm</span></div></div>
          <div class="row"><span class="icon"><i class="dot"></i></span><div>Centro da célula</div></div>
          <div class="row"><span class="icon"><i class="dash"></i></span><div>Limite externo da faixa</div></div>
          <div class="row"><span class="icon"><i class="border"></i></span><div>Fronteira entre países</div></div>
        </aside></html>`);
        await layout.evaluate(()=>Promise.all([...document.images].map(im=>im.decode())));
        const fits=await layout.locator('.legend').evaluate(el=>el.scrollWidth<=el.clientWidth && el.getBoundingClientRect().bottom<=innerHeight-12);
        if (!fits) throw Error('Legend does not fit.');
        const output=path.join(root,'figuras/fig_mapa_pbo_geografico_ngso.png');
        await layout.screenshot({path:output});
        await layout.screenshot({path:path.join(out,'preview.png'),scale:'css'});
        const report={...metadata,layerCounts,tilesLoaded,errors,legendFits:fits,
            nativeFrontend:'sharc/satellite/ngso/frontend',campaignAndFrontendUnmodified:true,
            noActivityFilter:true,satellitesAndBeamsHidden:true,dimensions:[3200,2000],views,anchor,
            colors:{nominal:'#ffc928',pbo:'#ffffff',bandEdge:'#60d8f7'},
            countryBordersHighlighted:true,credits,output};
        fs.writeFileSync(path.join(out,'validation.json'),JSON.stringify(report,null,2));
        console.log(JSON.stringify(report,null,2));
        await layout.close();
    } finally {
        server.closeAllConnections();server.close();
        if (browser) await browser.close();
    }
})().catch(e=>{console.error(e);process.exitCode=1;});
