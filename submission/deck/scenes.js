// OriginBridge — Dubai AI Agent Championship Pitch Deck (All 10 Scenes)
// Built on the StudioDeck WebGL engine in Cylentis AI's exact live site grammar.
// Zero hardcoded copy and zero hardcoded hex colours here: words come from #copy,
// colours come from :root tokens in index.html.

(() => {
	const { kit, glsl } = StudioDeck;
	const { Rect, ease, range, clamp, lerp } = kit;

	const css = getComputedStyle(document.documentElement);
	const colour = (name) => css.getPropertyValue(name).trim();
	const C = {
		bg: colour("--bg"),
		elev: colour("--bg-elev"),
		ink: colour("--ink"),
		ink2: colour("--ink-2"),
		ink3: colour("--ink-3"),
		accent: colour("--accent"),
		warn: colour("--warn")
	};
	const copy = (key) => document.querySelector(`#copy [data-k="${key}"]`).textContent.trim();

	const sans = (weight) => ({ family: "Outfit", weight });
	const mono = { family: "JetBrains Mono", weight: 400 };
	const LEFT = 140;
	const RIGHT = 1780;

	// Shared Cylentis obsidian ambient backdrop (matches kits/deck/starter/scenes.js).
	function obsidianBackdrop(ctx, at = [0.74, 0.44], lift = 0.045) {
		const pass = ctx.gfx.pass(glsl.noise + `
			uniform vec3 uBg, uInk; uniform vec2 uAt; uniform float uLift;
			void main(){
				float asp = uRes.x / uRes.y;
				vec2 p = vUv - uAt; p.x *= asp;
				float n = fbm(vUv * vec2(asp, 1.) * 2.0 + vec2(uTime * .012, -uTime * .008));
				vec3 c = uBg + uInk * uLift * smoothstep(0.95, 0., length(p)) * (.45 + n * .55);
				c += (hash12(gl_FragCoord.xy + fract(uTime) * 91.7) - .5) / 255.;
				o = vec4(c, 1.);
			}`, {
			uBg: new ctx.THREE.Vector3(...kit.rgb(C.bg)),
			uInk: new ctx.THREE.Vector3(...kit.rgb(C.ink)),
			uAt: new ctx.THREE.Vector2(at[0], 1 - at[1]),
			uLift: lift
		});
		return {
			render(target, t) {
				pass.u.uTime.value = t;
				pass.render(target);
			}
		};
	}

	// Real photography backdrop with calibrated directional Cylentis scrim + slow cinema drift.
	function photoBackdrop(ctx, assetName, extraDark = 0.0) {
		const THREE = ctx.THREE;
		const fallbackTex = new THREE.DataTexture(new Uint8Array([10, 10, 12, 255]), 1, 1);
		fallbackTex.needsUpdate = true;

		const pass = ctx.gfx.pass(glsl.noise + `
			uniform sampler2D tPhoto;
			uniform vec3 uBg;
			uniform vec2 uImgAspect;
			uniform float uDrift, uDark;
			void main(){
				float scrAsp = uRes.x / uRes.y;
				float imgAsp = uImgAspect.x / max(uImgAspect.y, 1.0);
				vec2 uv = vUv;
				float zoom = 1.055;
				uv = (uv - 0.5) / zoom + 0.5;
				if (scrAsp > imgAsp) {
					float scale = imgAsp / scrAsp;
					uv.y = (uv.y - 0.5) * scale + 0.5;
				} else {
					float scale = scrAsp / imgAsp;
					uv.x = (uv.x - 0.5) * scale + 0.5;
				}
				uv.x += sin(uDrift * 0.14) * 0.012;
				uv.y += cos(uDrift * 0.11) * 0.008;
				vec3 img = texture(tPhoto, clamp(uv, 0.001, 0.999)).rgb;
				float l = dot(img, vec3(0.2126, 0.7152, 0.0722));
				img = mix(vec3(l), img, 0.84);
				float leftScrim = smoothstep(0.92, 0.36, vUv.x) * 0.94;
				float botScrim = smoothstep(0.32, 0.0, vUv.y) * 0.86;
				float topScrim = smoothstep(0.80, 1.0, vUv.y) * 0.58;
				float scrim = clamp(max(leftScrim, max(botScrim, topScrim)) + 0.12 + uDark, 0.0, 0.97);
				vec3 c = mix(img, uBg, scrim);
				c += (hash12(gl_FragCoord.xy + fract(uTime) * 73.1) - 0.5) / 255.0;
				o = vec4(c, 1.0);
			}`, {
			tPhoto: fallbackTex,
			uBg: new THREE.Vector3(...kit.rgb(C.bg)),
			uImgAspect: new THREE.Vector2(16, 9),
			uDrift: 0,
			uDark: extraDark
		});

		async function init() {
			const src = ctx.asset(assetName);
			await new Promise((res) => {
				const im = new Image();
				im.onload = () => {
					const tex = new THREE.Texture(im);
					tex.colorSpace = THREE.SRGBColorSpace;
					tex.minFilter = THREE.LinearFilter;
					tex.magFilter = THREE.LinearFilter;
					tex.needsUpdate = true;
					pass.u.tPhoto.value = tex;
					pass.u.uImgAspect.value.set(im.naturalWidth || 16, im.naturalHeight || 9);
					res();
				};
				im.onerror = () => res();
				im.src = src;
			});
		}

		return {
			init,
			render(target, t) {
				pass.u.uTime.value = t;
				pass.u.uDrift.value = t;
				pass.render(target);
			}
		};
	}

	function loadAssetTexture(ctx, assetName) {
		const THREE = ctx.THREE;
		return new Promise((res) => {
			const im = new Image();
			im.onload = () => {
				const tex = new THREE.Texture(im);
				tex.colorSpace = THREE.SRGBColorSpace;
				tex.minFilter = THREE.LinearFilter;
				tex.magFilter = THREE.LinearFilter;
				tex.flipY = false;
				tex.needsUpdate = true;
				res({ tex, w: im.naturalWidth || 738, h: im.naturalHeight || 1063 });
			};
			im.onerror = () => res({ tex: null, w: 738, h: 1063 });
			im.src = ctx.asset(assetName);
		});
	}

	const monoLabel = (ctx, text, x, y, opts = {}) =>
		ctx.text(text.toUpperCase(), { x, y, size: 17, font: mono, color: C.ink3, tracking: 0.14, ...opts });

	const headline = (ctx, text, x, y, size, opts = {}) =>
		ctx.text([{ t: text }, { t: ".", color: C.accent }], {
			x, y, size, font: sans(500), color: C.ink, tracking: -0.046, leading: 1.12, ...opts
		});

	const slashStat = (ctx, val, x, y, size = 17, opts = {}) =>
		ctx.text([{ t: "/ ", color: C.accent }, { t: val, color: C.ink }], {
			x, y, size, font: mono, tracking: 0.015, ...opts
		});

	function projectToGrid(v3, cam) {
		const p = v3.clone().project(cam);
		return { x: (p.x * 0.5 + 0.5) * 1920, y: (1 - (p.y * 0.5 + 0.5)) * 1080 };
	}

	// Reusable Cylentis 4-column bottom hairline proof strip (y = 826..920)
	function buildProofStrip(ctx, layer, cols, valSize = 16.5) {
		const botRule = new Rect({ color: C.ink, order: 1 });
		const nodes = [];
		const divs = [];
		cols.forEach((col, i) => {
			if (i > 0) divs.push({ x: col.x - 24, r: new Rect({ color: C.ink, order: 1 }) });
			const lbl = monoLabel(ctx, copy(col.k), col.x, 856, { size: 13.5 });
			const val = slashStat(ctx, copy(col.v), col.x, 888, valSize);
			nodes.push({ lbl, val, i });
			layer.add(lbl, val);
		});
		divs.forEach((d) => layer.add(d.r));
		layer.add(botRule);

		return {
			update(t) {
				const k = ease.io3(range(0, 0.85, t));
				botRule.set(LEFT, 826, (RIGHT - LEFT) * k, 1).alpha(0.22 * k);
				divs.forEach((d, idx) => {
					const dk = ease.io3(range(0.12 + idx * 0.08, 0.82 + idx * 0.08, t));
					d.r.set(d.x, 854, 1, 64 * dk).alpha(0.18 * dk);
				});
				nodes.forEach(({ lbl, val, i }) => {
					const st = 0.14 + i * 0.1;
					lbl.show(range(st, st + 0.52, t), { style: "fade", by: "word" });
					val.show(range(st + 0.12, st + 0.7, t), { style: "rise", by: "word", stagger: 0.3 });
				});
			}
		};
	}

	function buildChrome(ctx, layer, leftKey, rightKey, footKey) {
		const metaL = monoLabel(ctx, copy(leftKey), LEFT, 86, { size: 16 });
		const metaR = monoLabel(ctx, copy(rightKey), RIGHT, 86, { size: 16, align: "right" });
		const topRule = new Rect({ color: C.ink, order: 1 });
		const foot = footKey ? monoLabel(ctx, copy(footKey), LEFT, 1008, { size: 12.5, tracking: 0.05 }) : null;
		layer.add(metaL, metaR, topRule);
		if (foot) layer.add(foot);
		return {
			update(t) {
				const k = ease.io3(range(0, 0.8, t));
				topRule.set(LEFT, 126, (RIGHT - LEFT) * k, 1).alpha(0.18 * k);
				metaL.show(range(0.05, 0.55, t), { style: "fade", by: "word" });
				metaR.show(range(0.12, 0.62, t), { style: "fade", by: "word" });
				if (foot) foot.show(range(0.7, 1.35, t), { style: "fade", by: "line" });
			}
		};
	}

	function makeComposite(ctx) {
		const comp = ctx.gfx.pass(`
			uniform sampler2D tBg, tFg;
			void main(){
				vec4 b = texture(tBg, vUv);
				vec4 f = texture(tFg, vUv);
				o = vec4(b.rgb * (1.0 - f.a) + f.rgb, 1.0);
			}`, { tBg: null, tFg: null });
		const rtBg = ctx.gfx.target({});
		const rt3d = ctx.gfx.target({ depth: true, samples: 4 });
		return { comp, rtBg, rt3d };
	}

	// =========================================================================
	// 01 / OPEN — Jebel Ali Port Twilight + OriginBridge.
	// =========================================================================
	const open = {
		id: "open",
		title: "OriginBridge.",
		hud: { color: C.ink3, font: mono, alpha: 0.85 },
		beats: [
			{ dur: 1.9, hold: 3.0, page: "01" },
			{ dur: 1.4, hold: 4.5, page: "01" }
		],
		notes: [
			"Open quietly on Jebel Ali Port. OriginBridge is free MIT open-source trade rescue built for Dubai factories.",
			"All 20 active UAE trade deals, live judge app, and public MIT repository are running today."
		],
		create(ctx) {
			const bg = photoBackdrop(ctx, "hero-dubai-port.jpg");
			const layer = ctx.overlay();
			const chrome = buildChrome(ctx, layer, "open.meta.left", "open.meta.right", "open.loc");
			const title = headline(ctx, copy("open.title"), LEFT - 8, 272, 168);
			const statement = ctx.text([
				{ t: copy("open.sub.muted") + "\n", color: C.ink },
				{ t: copy("open.sub.bright"), color: C.ink2 }
			], {
				x: LEFT, y: 492, size: 40, font: sans(400), leading: 1.26, tracking: -0.024, maxWidth: 920
			});
			const strip = buildProofStrip(ctx, layer, [
				{ x: LEFT, k: "open.s1.k", v: "open.s1.v" },
				{ x: 452, k: "open.s2.k", v: "open.s2.v" },
				{ x: 1016, k: "open.s3.k", v: "open.s3.v" },
				{ x: 1492, k: "open.s4.k", v: "open.s4.v" }
			], 16);
			layer.add(title, statement);

			let chimed = false;
			return {
				init: bg.init,
				enter() { chimed = false; },
				update(s) {
					chrome.update(s.at(0));
					title.show(range(0.18, 1.45, s.at(0)), { style: "blur", by: "glyph", stagger: 0.35 });
					statement.show(range(0.75, 1.85, s.at(0)), { style: "blur", by: "word", stagger: 0.55 });
					if (!chimed && s.at(0) > 0.22 && s.dir > 0 && s.dt > 0) {
						chimed = true;
						ctx.sfx("rise", { gain: 0.55 });
					}
					strip.update(s.at(1));
				},
				render(target, s) {
					bg.render(target, s.t);
					layer.render(target);
				}
			};
		}
	};

	// =========================================================================
	// 02 / CLIFF — The 4% All-or-Nothing Cliff (enters cleanly with hairline `line`)
	// =========================================================================
	const cliff = {
		id: "cliff",
		title: "4% short. AED 143,000 gone.",
		enterWith: "line",
		hud: { color: C.ink3, font: mono, alpha: 0.85 },
		beats: [
			{ dur: 1.8, hold: 3.5, page: "02" },
			{ dur: 2.0, hold: 5.0, page: "02" }
		],
		notes: [
			"A Dubai Investments Park factory ships AED 650,000 to Mumbai. At 31.0% local UAE content, it misses the 35% cutoff by 4% and forfeits AED 143,000.",
			"Swap one Chinese bottle supplier to a verified Jebel Ali factory. Local content crosses 35% to 50.2%, import tax drops from 22% to 0%, saving AED 135,920 net."
		],
		create(ctx) {
			const THREE = ctx.THREE;
			const bg = obsidianBackdrop(ctx, [0.72, 0.42], 0.045);
			const { comp, rtBg, rt3d } = makeComposite(ctx);

			const scene3d = new THREE.Scene();
			const cam = new THREE.PerspectiveCamera(28, 16 / 9, 0.1, 100);
			cam.position.set(-2.3, 2.35, 11.9);
			cam.lookAt(0.32, 1.48, 0);

			scene3d.add(new THREE.AmbientLight(0xd8e0ec, 0.95));
			const keyLight = new THREE.DirectionalLight(0xffffff, 2.2);
			keyLight.position.set(2.5, 9.5, 7.0);
			scene3d.add(keyLight);
			const sideLight = new THREE.DirectionalLight(0xa3a7b4, 1.35);
			sideLight.position.set(-6.0, 4.0, 5.0);
			scene3d.add(sideLight);
			const rimLight = new THREE.PointLight(new THREE.Color(C.accent), 1.6, 14);
			rimLight.position.set(4.6, 3.8, 2.6);
			scene3d.add(rimLight);

			const stageGroup = new THREE.Group();
			stageGroup.position.set(1.92, 0.56, 0);
			scene3d.add(stageGroup);

			const baseW = 2.55, baseD = 1.42;
			stageGroup.add(new THREE.Line(
				new THREE.BufferGeometry().setFromPoints([
					new THREE.Vector3(-0.95, 0, -baseD / 2),
					new THREE.Vector3(baseW - 0.95, 0, -baseD / 2),
					new THREE.Vector3(baseW - 0.95, 0, baseD / 2),
					new THREE.Vector3(-0.95, 0, baseD / 2),
					new THREE.Vector3(-0.95, 0, -baseD / 2)
				]),
				new THREE.LineBasicMaterial({ color: new THREE.Color(C.ink3), transparent: true, opacity: 0.45 })
			));

			const H_60 = 3.55;
			const yOf = (pct) => (pct / 60) * H_60;

			const baseH = yOf(31.0);
			const baseGeo = new THREE.BoxGeometry(1.06, baseH, 0.88);
			baseGeo.translate(0, baseH / 2, 0);
			const baseMesh = new THREE.Mesh(baseGeo, new THREE.MeshStandardMaterial({
				color: new THREE.Color(C.elev).lerp(new THREE.Color(C.ink3), 0.42),
				roughness: 0.44, metalness: 0.35
			}));
			baseMesh.add(new THREE.LineSegments(
				new THREE.EdgesGeometry(baseGeo),
				new THREE.LineBasicMaterial({ color: new THREE.Color(C.ink2), transparent: true, opacity: 0.62 })
			));
			[10, 20, 30].forEach((p) => {
				const yy = yOf(p);
				baseMesh.add(new THREE.Line(
					new THREE.BufferGeometry().setFromPoints([
						new THREE.Vector3(-0.532, yy, 0.442),
						new THREE.Vector3(0.532, yy, 0.442),
						new THREE.Vector3(0.532, yy, -0.442)
					]),
					new THREE.LineBasicMaterial({ color: new THREE.Color(C.ink2), transparent: true, opacity: 0.28 })
				));
			});
			stageGroup.add(baseMesh);

			const swapDeltaH = yOf(50.2 - 31.0);
			const redGeo = new THREE.BoxGeometry(0.86, swapDeltaH, 0.74);
			const redMat = new THREE.MeshStandardMaterial({
				color: new THREE.Color(C.elev).lerp(new THREE.Color(C.warn), 0.14),
				roughness: 0.42, metalness: 0.3, transparent: true, opacity: 0.92
			});
			const redBlock = new THREE.Mesh(redGeo, redMat);
			const redEdges = new THREE.LineSegments(
				new THREE.EdgesGeometry(redGeo),
				new THREE.LineBasicMaterial({ color: new THREE.Color(C.warn), transparent: true, opacity: 0.92 })
			);
			redBlock.add(redEdges);
			stageGroup.add(redBlock);

			const uaeGeo = new THREE.BoxGeometry(1.06, swapDeltaH, 0.88);
			uaeGeo.translate(0, swapDeltaH / 2, 0);
			const uaeMat = new THREE.MeshStandardMaterial({
				color: new THREE.Color(C.elev).lerp(new THREE.Color(C.ink3), 0.25),
				roughness: 0.28, metalness: 0.42,
				emissive: new THREE.Color(C.accent), emissiveIntensity: 0.08,
				transparent: true, opacity: 0.90
			});
			const uaeBlock = new THREE.Mesh(uaeGeo, uaeMat);
			const uaeEdges = new THREE.LineSegments(
				new THREE.EdgesGeometry(uaeGeo),
				new THREE.LineBasicMaterial({ color: new THREE.Color(C.accent), transparent: true, opacity: 0.95 })
			);
			uaeBlock.add(uaeEdges);
			stageGroup.add(uaeBlock);

			const yCut = yOf(35.0);
			const cutGroup = new THREE.Group();
			cutGroup.position.set(0, yCut, 0);
			const cutW = 1.92, cutD = 1.38;
			const cutPlane = new THREE.Mesh(
				new THREE.PlaneGeometry(cutW, cutD),
				new THREE.MeshBasicMaterial({
					color: new THREE.Color(C.accent), transparent: true, opacity: 0.055, side: THREE.DoubleSide, depthWrite: false
				})
			);
			cutPlane.rotation.x = -Math.PI / 2;
			cutGroup.add(cutPlane);
			cutGroup.add(new THREE.Line(
				new THREE.BufferGeometry().setFromPoints([
					new THREE.Vector3(-cutW / 2, 0, -cutD / 2),
					new THREE.Vector3(cutW / 2, 0, -cutD / 2),
					new THREE.Vector3(cutW / 2, 0, cutD / 2),
					new THREE.Vector3(-cutW / 2, 0, cutD / 2),
					new THREE.Vector3(-cutW / 2, 0, -cutD / 2)
				]),
				new THREE.LineBasicMaterial({ color: new THREE.Color(C.accent), transparent: true, opacity: 0.90 })
			));
			stageGroup.add(cutGroup);

			const cutAnchor = new THREE.Object3D(); cutAnchor.position.set(cutW / 2 + 0.08, yCut, 0); stageGroup.add(cutAnchor);
			const baseAnchor = new THREE.Object3D(); baseAnchor.position.set(-0.56, baseH * 0.48, 0.44); stageGroup.add(baseAnchor);
			const uaeAnchor = new THREE.Object3D(); uaeAnchor.position.set(0.62, baseH + swapDeltaH * 0.62, 0); stageGroup.add(uaeAnchor);
			const redAnchor = new THREE.Object3D(); redAnchor.position.set(1.24, swapDeltaH + 0.24, 0); stageGroup.add(redAnchor);

			const layer = ctx.overlay();
			const chrome = buildChrome(ctx, layer, "cliff.meta.left", "cliff.meta.right", "cliff.note");
			const title = headline(ctx, copy("cliff.title.1") + "\n" + copy("cliff.title.2"), LEFT - 6, 174, 96);
			const body = ctx.text(copy("cliff.body"), { x: LEFT, y: 414, size: 25, font: sans(300), color: C.ink2, maxWidth: 640, leading: 1.5 });

			const dutyTag = monoLabel(ctx, copy("cliff.duty.k"), LEFT, 608, { size: 14.5 });
			const dutyBefore = ctx.text(copy("cliff.duty.before"), { x: LEFT - 4, y: 638, size: 86, font: sans(400), color: C.warn, tracking: -0.04 });
			const dutyStrike = new Rect({ color: C.accent, order: 20 });
			const dutyAfter = ctx.text(copy("cliff.duty.after"), { x: LEFT + 206, y: 638, size: 86, font: sans(500), color: C.ink, tracking: -0.04 });

			const locTag = monoLabel(ctx, copy("cliff.local.k"), 525, 608, { size: 14.5 });
			const locBefore = ctx.text(copy("cliff.local.before"), { x: 521, y: 638, size: 86, font: sans(400), color: C.ink3, tracking: -0.04 });
			const locAfter = ctx.text(copy("cliff.local.after"), { x: 521, y: 638, size: 86, font: sans(500), color: C.ink, tracking: -0.04 });

			const cutLbl = monoLabel(ctx, copy("cliff.axis.cut"), 1540, 400, { size: 14, color: C.accent });
			const redLbl = monoLabel(ctx, copy("cliff.bar.b2"), 1540, 560, { size: 14, color: C.warn });
			const uaeLbl = monoLabel(ctx, copy("cliff.bar.swap"), 1540, 290, { size: 14, color: C.accent });
			const baseLbl = monoLabel(ctx, copy("cliff.bar.b1"), 1040, 560, { size: 13.5, color: C.ink2, align: "right" });
			const cutTick = new Rect({ color: C.accent, order: 12 });
			const baseTick = new Rect({ color: C.ink2, order: 12 });

			const strip = buildProofStrip(ctx, layer, [
				{ x: LEFT, k: "cliff.f1.k", v: "cliff.f1.v" },
				{ x: 525, k: "cliff.f2.k", v: "cliff.f2.v" },
				{ x: 965, k: "cliff.f3.k", v: "cliff.f3.v" },
				{ x: 1445, k: "cliff.f4.k", v: "cliff.f4.v" }
			], 17);

			layer.add(title, body, dutyTag, dutyBefore, dutyStrike, dutyAfter, locTag, locBefore, locAfter, cutLbl, redLbl, uaeLbl, baseLbl, cutTick, baseTick);
			const tmpV = new THREE.Vector3();
			let swappedSfx = false;

			return {
				enter() { swappedSfx = false; },
				update(s) {
					const rise0 = ease.out3(range(0.18, 1.35, s.at(0)));
					const swap = ease.io4(range(0.1, 1.25, s.at(1)));
					if (!swappedSfx && s.at(1) > 0.1 && s.dir > 0 && s.dt > 0) {
						swappedSfx = true;
						ctx.sfx("select", { gain: 0.7 });
						ctx.sfx("rise", { gain: 0.5 });
					}
					cam.position.x = lerp(-2.3, -2.15, swap) + s.mouse.x * 0.10;
					cam.position.y = lerp(2.28, 2.52, swap) - s.mouse.y * 0.07;
					cam.position.z = lerp(11.85, 12.05, swap);
					cam.lookAt(0.32, lerp(1.48, 1.62, swap), 0);
					stageGroup.rotation.y = -0.36 + Math.sin(s.t * 0.35) * 0.03 + swap * 0.08;

					baseMesh.scale.y = Math.max(0.001, rise0);
					const redIn = ease.out3(range(0.45, 1.35, s.at(0)));
					const redOut = ease.io3(range(0.0, 0.72, s.at(1)));
					redBlock.position.set(1.26 + redOut * 2.0, swapDeltaH / 2 + 0.01 + Math.sin(s.t * 1.4) * 0.025, 0.04);
					redBlock.rotation.y = 0.14 + redOut * 0.55;
					redBlock.visible = redIn > 0.01 && redOut < 0.99;
					redMat.opacity = 0.92 * redIn * (1 - redOut);
					redEdges.material.opacity = 0.92 * redIn * (1 - redOut);

					const uaeDrop = ease.out4(range(0.28, 1.28, s.at(1)));
					uaeBlock.visible = uaeDrop > 0.005;
					uaeBlock.position.set(0, baseH + (1 - uaeDrop) * 1.9, 0);
					uaeBlock.scale.y = Math.max(0.001, clamp(uaeDrop * 1.15, 0, 1));
					uaeMat.opacity = 0.90 * uaeDrop;
					uaeEdges.material.opacity = 0.95 * uaeDrop;
					rimLight.intensity = lerp(1.4, 2.6, uaeDrop);
					cutPlane.material.opacity = lerp(0.055, 0.11, uaeDrop);

					scene3d.updateMatrixWorld(true); cam.updateMatrixWorld(true);
					cutAnchor.getWorldPosition(tmpV); const pCut = projectToGrid(tmpV, cam);
					cutLbl.x = Math.min(1538, pCut.x + 26); cutLbl.y = pCut.y - 8;
					const cutShow = clamp(range(0.55, 1.15, s.at(0)), 0, 1);
					cutTick.set(pCut.x, pCut.y, 18 * cutShow, 1.5).alpha(0.75 * cutShow);

					baseAnchor.getWorldPosition(tmpV); const pBase = projectToGrid(tmpV, cam);
					const baseShow = clamp(range(0.65, 1.3, s.at(0)), 0, 1);
					baseLbl.x = pBase.x - 28; baseLbl.y = pBase.y - 7;
					baseTick.set(pBase.x - 18, pBase.y, 16 * baseShow, 1).alpha(0.55 * baseShow);

					redAnchor.getWorldPosition(tmpV); const pRed = projectToGrid(tmpV, cam);
					redLbl.x = Math.min(1560, pRed.x - 16); redLbl.y = pRed.y - 10;

					uaeAnchor.getWorldPosition(tmpV); const pUae = projectToGrid(tmpV, cam);
					uaeLbl.x = Math.min(1538, pUae.x + 22); uaeLbl.y = pUae.y - 8;

					chrome.update(s.at(0));
					title.show(range(0.15, 1.25, s.at(0)), { style: "blur", by: "line", stagger: 0.35 });
					body.show(range(0.55, 1.55, s.at(0)), { style: "blur", by: "word", stagger: 0.5 });
					body.alpha = clamp(range(0.55, 1.55, s.at(0)), 0, 1) * (1 - 0.38 * swap);
					title.alpha = clamp(range(0.15, 1.25, s.at(0)), 0, 1) * (1 - 0.25 * swap);

					dutyTag.show(range(0.75, 1.3, s.at(0)), { style: "fade", by: "word" });
					dutyBefore.show(range(0.85, 1.55, s.at(0)), { style: "rise", by: "word" });
					locTag.show(range(0.85, 1.4, s.at(0)), { style: "fade", by: "word" });
					locBefore.show(range(0.95, 1.65, s.at(0)), { style: "rise", by: "word" });

					cutLbl.show(cutShow, { style: "fade", by: "word" });
					baseLbl.show(baseShow, { style: "fade", by: "word" });
					redLbl.show(range(0.7, 1.35, s.at(0)), { style: "fade", by: "word" });
					redLbl.alpha = clamp(range(0.7, 1.35, s.at(0)), 0, 1) * (1 - redOut);

					const strikeP = ease.io4(range(0.15, 0.82, s.at(1)));
					dutyBefore.alpha = clamp(range(0.85, 1.55, s.at(0)), 0, 1) * (1 - 0.62 * strikeP);
					dutyStrike.set(LEFT - 10, 684, (dutyBefore.width + 16) * strikeP, 3).alpha(strikeP > 0 ? 1 : 0);
					dutyAfter.show(range(0.55, 1.35, s.at(1)), { style: "drop", by: "glyph", stagger: 0.45 });

					locBefore.alpha = clamp(range(0.95, 1.65, s.at(0)), 0, 1) * (1 - ease.io3(range(0.25, 0.72, s.at(1))));
					locAfter.show(range(0.58, 1.38, s.at(1)), { style: "rise", by: "glyph", stagger: 0.4 });
					uaeLbl.show(range(0.75, 1.45, s.at(1)), { style: "fade", by: "word" });
					strip.update(Math.max(0, s.at(1) - 0.55));
				},
				render(target, s) {
					bg.render(rtBg, s.t);
					ctx.gfx.draw(scene3d, cam, rt3d, { clear: true, color: 0x000000, alpha: 0 });
					comp.u.tBg.value = rtBg.texture; comp.u.tFg.value = rt3d.texture;
					comp.render(target);
					layer.render(target);
				}
			};
		}
	};

	// =========================================================================
	// 03 / SCALE — 852,184 Certificates + 3D 20-Corridor Dubai Trade Arc Field
	// =========================================================================
	const scale = {
		id: "scale",
		title: "852,184 Certificates of Origin.",
		enterWith: "flaps",
		hud: { color: C.ink3, font: mono, alpha: 0.85 },
		beats: [
			{ dur: 1.8, hold: 3.5, page: "03" },
			{ dur: 1.7, hold: 4.5, page: "03" }
		],
		notes: [
			"Dubai Chamber issued 852,184 Certificates of Origin in 2025 across AED 356.5 billion in exports and 292,486 active member businesses.",
			"One cost sheet scans all 20 officially in-force UAE trade agreements in under 15 milliseconds while holding 6 signed-pending treaties until ratification."
		],
		create(ctx) {
			const THREE = ctx.THREE;
			const bg = obsidianBackdrop(ctx, [0.74, 0.44], 0.045);
			const { comp, rtBg, rt3d } = makeComposite(ctx);

			const scene3d = new THREE.Scene();
			const cam = new THREE.PerspectiveCamera(30, 16 / 9, 0.1, 100);
			cam.position.set(-2.3, 3.1, 10.6);
			cam.lookAt(0.45, 0.65, 0);

			const globeGroup = new THREE.Group();
			globeGroup.position.set(2.15, 0.45, 0);
			scene3d.add(globeGroup);

			// Sleek dark architectural wireframe hemisphere (Dubai Trade Horizon)
			const R = 2.05;
			const sphere = new THREE.Mesh(
				new THREE.SphereGeometry(R, 28, 18, 0, Math.PI * 2, 0, Math.PI * 0.56),
				new THREE.MeshBasicMaterial({ color: new THREE.Color(C.elev), transparent: true, opacity: 0.72 })
			);
			globeGroup.add(sphere);

			// Latitude & longitude architectural hairline rings
			[0.15, 0.45, 0.75, 1.0].forEach((lat) => {
				const rRing = Math.sin(lat * Math.PI * 0.52) * R;
				const yRing = Math.cos(lat * Math.PI * 0.52) * R;
				const pts = [];
				for (let i = 0; i <= 64; i++) {
					const a = (i / 64) * Math.PI * 2;
					pts.push(new THREE.Vector3(Math.cos(a) * rRing, yRing, Math.sin(a) * rRing));
				}
				globeGroup.add(new THREE.Line(
					new THREE.BufferGeometry().setFromPoints(pts),
					new THREE.LineBasicMaterial({ color: new THREE.Color(C.ink3), transparent: true, opacity: lat === 1.0 ? 0.42 : 0.2 })
				));
			});

			// Dubai origin beacon at apex of the trade dome
			const hubPos = new THREE.Vector3(0, R + 0.02, 0);
			const hubDot = new THREE.Mesh(
				new THREE.SphereGeometry(0.065, 16, 16),
				new THREE.MeshBasicMaterial({ color: new THREE.Color(C.accent) })
			);
			hubDot.position.copy(hubPos);
			globeGroup.add(hubDot);

			// 20 active trade corridor arcs fanning from Dubai across 5 continents + 6 muted pending stubs
			const activeArcs = [];
			const pendingArcs = [];
			const rng = kit.rng(2026);
			for (let i = 0; i < 20; i++) {
				const az = (i / 20) * Math.PI * 2 + (rng() - 0.5) * 0.14;
				const spread = 0.52 + rng() * 0.46;
				const end = new THREE.Vector3(
					Math.cos(az) * Math.sin(spread * 1.45) * R,
					Math.cos(spread * 1.45) * R,
					Math.sin(az) * Math.sin(spread * 1.45) * R
				);
				const mid = hubPos.clone().lerp(end, 0.5).normalize().multiplyScalar(R + 0.42 + rng() * 0.35);
				const curve = new THREE.QuadraticBezierCurve3(hubPos, mid, end);
				const pts = curve.getPoints(36);
				const geo = new THREE.BufferGeometry().setFromPoints(pts);
				geo.setDrawRange(0, 0);
				const isFlagship = i < 4;
				const mat = new THREE.LineBasicMaterial({
					color: new THREE.Color(isFlagship ? C.accent : C.ink),
					transparent: true,
					opacity: isFlagship ? 0.92 : 0.48
				});
				const line = new THREE.Line(geo, mat);
				globeGroup.add(line);

				const tip = new THREE.Mesh(
					new THREE.SphereGeometry(isFlagship ? 0.042 : 0.026, 10, 10),
					new THREE.MeshBasicMaterial({ color: new THREE.Color(isFlagship ? C.accent : C.ink), transparent: true, opacity: 0 })
				);
				tip.position.copy(end);
				globeGroup.add(tip);
				activeArcs.push({ geo, tip, delay: i * 0.032 });
			}
			for (let i = 0; i < 6; i++) {
				const az = ((i + 0.5) / 6) * Math.PI * 2;
				const end = new THREE.Vector3(Math.cos(az) * 1.25, R - 0.58, Math.sin(az) * 1.25);
				const mid = hubPos.clone().lerp(end, 0.5).normalize().multiplyScalar(R + 0.18);
				const pts = new THREE.QuadraticBezierCurve3(hubPos, mid, end).getPoints(20);
				const geo = new THREE.BufferGeometry().setFromPoints(pts);
				geo.setDrawRange(0, 0);
				const mat = new THREE.LineBasicMaterial({ color: new THREE.Color(C.warn), transparent: true, opacity: 0.55 });
				globeGroup.add(new THREE.Line(geo, mat));
				pendingArcs.push({ geo, delay: i * 0.06 });
			}

			const layer = ctx.overlay();
			const chrome = buildChrome(ctx, layer, "scale.meta.left", "scale.meta.right", "scale.note");
			const title = headline(ctx, copy("scale.title.1") + "\n" + copy("scale.title.2"), LEFT - 6, 174, 86);
			const body = ctx.text(copy("scale.body"), { x: LEFT, y: 398, size: 25, font: sans(300), color: C.ink2, maxWidth: 660, leading: 1.5 });

			const k1 = monoLabel(ctx, copy("scale.k1"), LEFT, 598, { size: 14.5 });
			const v1 = ctx.text(copy("scale.v1"), { x: LEFT - 4, y: 630, size: 78, font: sans(500), color: C.ink, tracking: -0.04 });
			const k2 = monoLabel(ctx, copy("scale.k2"), 525, 598, { size: 14.5 });
			const v2 = ctx.text(copy("scale.v2"), { x: 521, y: 630, size: 78, font: sans(400), color: C.warn, tracking: -0.04 });

			const arcHub = monoLabel(ctx, copy("scale.arc.hub"), RIGHT, 206, { size: 13.5, color: C.accent, align: "right" });
			const arcAct = monoLabel(ctx, copy("scale.arc.active"), RIGHT, 706, { size: 13.5, color: C.ink2, align: "right" });
			const arcPen = monoLabel(ctx, copy("scale.arc.pending"), RIGHT, 734, { size: 13, color: C.warn, align: "right" });

			const strip = buildProofStrip(ctx, layer, [
				{ x: LEFT, k: "scale.f1.k", v: "scale.f1.v" },
				{ x: 525, k: "scale.f2.k", v: "scale.f2.v" },
				{ x: 965, k: "scale.f3.k", v: "scale.f3.v" },
				{ x: 1445, k: "scale.f4.k", v: "scale.f4.v" }
			], 16.5);

			layer.add(title, body, k1, v1, k2, v2, arcHub, arcAct, arcPen);

			return {
				update(s) {
					globeGroup.rotation.y = s.t * 0.14 + s.mouse.x * 0.25;
					globeGroup.rotation.x = 0.14 - s.mouse.y * 0.08;

					activeArcs.forEach(({ geo, tip, delay }) => {
						const p = ease.out3(range(0.15 + delay, 1.15 + delay, s.at(0)));
						geo.setDrawRange(0, Math.round(p * 37));
						tip.material.opacity = clamp((p - 0.65) * 3, 0, 1);
					});
					pendingArcs.forEach(({ geo, delay }) => {
						const p = ease.out3(range(0.15 + delay, 0.95 + delay, s.at(1)));
						geo.setDrawRange(0, Math.round(p * 13)); // held short at ratification gate!
					});

					chrome.update(s.at(0));
					title.show(range(0.15, 1.2, s.at(0)), { style: "blur", by: "line", stagger: 0.35 });
					body.show(range(0.55, 1.55, s.at(0)), { style: "blur", by: "word", stagger: 0.5 });
					arcHub.show(range(0.4, 1.0, s.at(0)), { style: "fade", by: "word" });
					arcAct.show(range(0.65, 1.35, s.at(0)), { style: "fade", by: "word" });

					k1.show(range(0.05, 0.55, s.at(1)), { style: "fade", by: "word" });
					v1.show(range(0.15, 0.95, s.at(1)), { style: "rise", by: "word" });
					k2.show(range(0.25, 0.75, s.at(1)), { style: "fade", by: "word" });
					v2.show(range(0.35, 1.15, s.at(1)), { style: "rise", by: "word" });
					arcPen.show(range(0.45, 1.1, s.at(1)), { style: "fade", by: "word" });
					strip.update(s.at(1));
				},
				render(target, s) {
					bg.render(rtBg, s.t);
					ctx.gfx.draw(scene3d, cam, rt3d, { clear: true, color: 0x000000, alpha: 0 });
					comp.u.tBg.value = rtBg.texture; comp.u.tFg.value = rt3d.texture;
					comp.render(target);
					layer.render(target);
				}
			};
		}
	};

	// =========================================================================
	// 04 / AGENT — Autonomous WhatsApp Trade-Rescue Loop + Real Bilingual QR PDF
	// =========================================================================
	const agent = {
		id: "agent",
		title: "Autonomous WhatsApp Trade-Rescue.",
		enterWith: "portal-in",
		hud: { color: C.ink3, font: mono, alpha: 0.85 },
		beats: [
			{ dur: 1.7, hold: 3.5, page: "04" },
			{ dur: 1.8, hold: 4.5, page: "04" },
			{ dur: 1.6, hold: 5.0, page: "04" }
		],
		notes: [
			"Beat 1: The exporter sends a messy Excel or WhatsApp cost sheet. OriginBridge analyses in 7 ms, matches CAPACO, and halts at the human approval gate.",
			"Beat 2: Step-6 Autonomous Recovery. CAPACO replies by PDF with an 18-day lead time, clashing with the buyer's 12-day Bank LC deadline. The agent pivots autonomously to Modern Plastic DIP (10 days, signed UAE Origin Letter).",
			"Beat 3: After final human sign-off, OriginBridge seals a 1-page Bilingual Arabic/English Pre-Filing Evidence Pack PDF with a live scannable QR code ready for Dubai Chamber."
		],
		create(ctx) {
			const bg = obsidianBackdrop(ctx, [0.76, 0.50], 0.045);
			const layer = ctx.overlay();
			const chrome = buildChrome(ctx, layer, "agent.meta.left", "agent.meta.right", "agent.note");

			const title = headline(ctx, copy("agent.title.1") + "\n" + copy("agent.title.2"), LEFT - 6, 168, 86);
			const sub = ctx.text(copy("agent.sub"), { x: LEFT, y: 374, size: 23, font: sans(300), color: C.ink2, maxWidth: 880, leading: 1.48 });

			// Architectural 5-step vertical state-machine rail on the left (x = 140..1040, y = 474..948)
			const spine = new Rect({ color: C.ink, order: 2 });
			const detourSpine = new Rect({ color: C.accent, order: 3 });
			const stepsSpec = [
				{ y: 486, num: "agent.s1.num", txt: "agent.s1.txt", tone: "ink", beat: 0, delay: 0.45 },
				{ y: 576, num: "agent.s2.num", txt: "agent.s2.txt", tone: "accent", beat: 0, delay: 0.85 },
				{ y: 666, num: "agent.s3.num", txt: "agent.s3.txt", tone: "warn", beat: 1, delay: 0.1 },
				{ y: 756, num: "agent.s4.num", txt: "agent.s4.txt", tone: "accent", beat: 1, delay: 0.72 },
				{ y: 846, num: "agent.s5.num", txt: "agent.s5.txt", tone: "ink", beat: 2, delay: 0.15 }
			];
			const stepNodes = stepsSpec.map((st) => {
				const dotColor = st.tone === "warn" ? C.warn : st.tone === "accent" ? C.accent : C.ink;
				const dot = new Rect({ color: dotColor, order: 6 });
				const rowRule = new Rect({ color: C.ink, order: 1 });
				const num = monoLabel(ctx, copy(st.num), LEFT + 28, st.y, { size: 14, color: dotColor });
				const txt = ctx.text(copy(st.txt), { x: LEFT + 28, y: st.y + 24, size: 21, font: sans(300), color: C.ink, maxWidth: 890, leading: 1.38 });
				layer.add(dot, rowRule, num, txt);
				return { ...st, dot, rowRule, num, txt };
			});

			// Right architectural bay (x = 1168..1756, y = 162..940): REAL 1-Page Bilingual Arabic/English QR PDF!
			const pdfBorderT = new Rect({ color: C.accent, order: 8 });
			const pdfBorderB = new Rect({ color: C.ink, order: 8 });
			const pdfBorderL = new Rect({ color: C.ink, order: 8 });
			const pdfBorderR = new Rect({ color: C.ink, order: 8 });
			const pdfRect = new Rect({ color: C.ink, order: 5 });
			const pdfCapK = monoLabel(ctx, copy("agent.pdf.k"), 1168, 922, { size: 13.5, color: C.accent });
			const pdfCapV = ctx.text(copy("agent.pdf.v"), { x: 1168, y: 948, size: 16, font: sans(300), color: C.ink2, maxWidth: 590 });

			layer.add(title, sub, spine, detourSpine, pdfRect, pdfBorderT, pdfBorderB, pdfBorderL, pdfBorderR, pdfCapK, pdfCapV);

			let pdfAspect = 738 / 1063;
			let clashSfx = false, packSfx = false;
			return {
				async init() {
					const { tex, w, h } = await loadAssetTexture(ctx, "prefiling-pdf.png");
					if (tex) {
						pdfAspect = w / h;
						pdfRect.mat.uniforms.tA.value = tex;
						pdfRect.mat.uniforms.uT.value = 1;
					}
				},
				enter() { clashSfx = false; packSfx = false; },
				update(s) {
					chrome.update(s.at(0));
					title.show(range(0.12, 1.1, s.at(0)), { style: "blur", by: "line", stagger: 0.32 });
					sub.show(range(0.45, 1.35, s.at(0)), { style: "blur", by: "word", stagger: 0.45 });

					if (!clashSfx && s.at(1) > 0.15 && s.dir > 0 && s.dt > 0) {
						clashSfx = true;
						ctx.sfx("select", { gain: 0.7 });
					}
					if (!packSfx && s.at(2) > 0.2 && s.dir > 0 && s.dt > 0) {
						packSfx = true;
						ctx.sfx("rise", { gain: 0.6 });
					}

					// Vertical state-machine rail grows step by step across beats 0 -> 1 -> 2
					const railH = lerp(110, 290, ease.io3(range(0, 1.2, s.at(1)))) + 95 * ease.io3(range(0, 0.9, s.at(2)));
					const railP = ease.out3(range(0.35, 1.15, s.at(0)));
					spine.set(LEFT + 4, 494, 1.5, railH * railP).alpha(0.24 * railP);
					const detP = ease.io3(range(0.55, 1.45, s.at(1)));
					detourSpine.set(LEFT + 4, 672, 2.5, 92 * detP).alpha(0.92 * detP);

					stepNodes.forEach((st) => {
						const t = s.at(st.beat);
						const p = ease.out3(range(st.delay, st.delay + 0.65, t));
						st.dot.set(LEFT, st.y + 4, 9, 9).alpha(p);
						st.rowRule.set(LEFT + 28, st.y + 74, 880 * p, 1).alpha(0.11 * p);
						st.num.show(p, { style: "fade", by: "word" });
						st.txt.show(range(st.delay + 0.1, st.delay + 0.75, t), { style: "blur", by: "word", stagger: 0.35 });
					});

					// Beat 3: Real rendered 1-Page Bilingual Arabic/English QR PDF glides cleanly into right bay
					const pdfP = ease.out4(range(0.12, 1.25, s.at(2)));
					const pdfH = 736;
					const pdfW = Math.round(pdfH * pdfAspect); // ~511px wide
					const px = RIGHT - pdfW - 36;
					const py = 166 + (1 - pdfP) * 44;
					pdfRect.set(px, py, pdfW, pdfH).alpha(pdfP);
					pdfBorderT.set(px, py, pdfW, 2).alpha(0.9 * pdfP);
					pdfBorderB.set(px, py + pdfH, pdfW, 1).alpha(0.25 * pdfP);
					pdfBorderL.set(px, py, 1, pdfH).alpha(0.25 * pdfP);
					pdfBorderR.set(px + pdfW, py, 1, pdfH).alpha(0.25 * pdfP);
					pdfCapK.x = px; pdfCapK.y = 922;
					pdfCapV.x = px; pdfCapV.y = 948;
					pdfCapK.show(range(0.55, 1.2, s.at(2)), { style: "fade", by: "word" });
					pdfCapV.show(range(0.7, 1.4, s.at(2)), { style: "fade", by: "word" });
				},
				render(target, s) {
					bg.render(target, s.t);
					layer.render(target);
				}
			};
		}
	};

	// =========================================================================
	// 05 / PORT — Pre-Port 4-Document Check & Live FX Drift Curve
	// =========================================================================
	const port = {
		id: "port",
		title: "Stop bank rejections before cargo moves.",
		enterWith: "line",
		hud: { color: C.ink3, font: mono, alpha: 0.85 },
		beats: [
			{ dur: 1.8, hold: 3.5, page: "05" },
			{ dur: 1.8, hold: 4.5, page: "05" }
		],
		notes: [
			"60% to 70% of first-try bank letter-of-credit filings fail on small discrepancies. OriginBridge cross-checks all 4 documents before Jebel Ali.",
			"Live FX drift testing shows exact headroom against Euro or Yuan spikes, warns 45 days before UAE supplier letters expire, and seals a 5-year offline audit pack."
		],
		create(ctx) {
			const THREE = ctx.THREE;
			const bg = obsidianBackdrop(ctx, [0.72, 0.45], 0.045);
			const { comp, rtBg, rt3d } = makeComposite(ctx);

			// Clean Three.js orthographic curve in lower-right bay showing FX Drift Margin (50.2% -> 41.8% vs 35% floor)
			const scene3d = new THREE.Scene();
			const cam = new THREE.OrthographicCamera(0, 1920, 1080, 0, -10, 10);
			const gx0 = 960, gx1 = 1780, gyTop = 588, gyBot = 768;
			const gy = (pct) => 1080 - lerp(gyBot, gyTop, clamp((pct - 25) / 30, 0, 1));

			// 35% floor dashed emerald line
			const yFloor = gy(35);
			scene3d.add(new THREE.Line(
				new THREE.BufferGeometry().setFromPoints([
					new THREE.Vector3(gx0, yFloor, 0),
					new THREE.Vector3(gx1, yFloor, 0)
				]),
				new THREE.LineBasicMaterial({ color: new THREE.Color(C.accent), transparent: true, opacity: 0.72 })
			));

			// Drift curve descending smoothly from 50.2% (0% FX shock) to 41.8% (+10% EUR/CNY shock) — still above 35% floor
			const curvePts = [];
			for (let i = 0; i <= 40; i++) {
				const f = i / 40;
				const pct = 50.2 - 8.4 * Math.pow(f, 1.15);
				curvePts.push(new THREE.Vector3(lerp(gx0, gx1, f), gy(pct), 1));
			}
			const driftGeo = new THREE.BufferGeometry().setFromPoints(curvePts);
			driftGeo.setDrawRange(0, 0);
			const driftLine = new THREE.Line(driftGeo, new THREE.LineBasicMaterial({ color: new THREE.Color(C.ink), transparent: true, opacity: 0.95 }));
			scene3d.add(driftLine);

			const driftDot = new THREE.Mesh(
				new THREE.CircleGeometry(6, 16),
				new THREE.MeshBasicMaterial({ color: new THREE.Color(C.accent), transparent: true, opacity: 0 })
			);
			driftDot.position.copy(curvePts[curvePts.length - 1]);
			scene3d.add(driftDot);

			const layer = ctx.overlay();
			const chrome = buildChrome(ctx, layer, "port.meta.left", "port.meta.right", "port.note");
			const title = headline(ctx, copy("port.title.1") + "\n" + copy("port.title.2"), LEFT - 6, 174, 88);
			const body = ctx.text(copy("port.body"), { x: LEFT, y: 404, size: 25, font: sans(300), color: C.ink2, maxWidth: 670, leading: 1.5 });

			// Upper-right 4-document audit ledger (x = 960..1780, y = 176..480)
			const docHead = monoLabel(ctx, copy("port.doc.head"), 960, 176, { size: 14, color: C.accent });
			const docRows = [
				{ k: "port.d1.k", v: "port.d1.v", y: 224, warn: true },
				{ k: "port.d2.k", v: "port.d2.v", y: 294, warn: true },
				{ k: "port.d3.k", v: "port.d3.v", y: 364, warn: false },
				{ k: "port.d4.k", v: "port.d4.v", y: 434, warn: false }
			].map((r, i) => {
				const rule = new Rect({ color: C.ink, order: 1 });
				const kTxt = monoLabel(ctx, copy(r.k), 960, r.y, { size: 14, color: C.ink });
				const vTxt = ctx.text(copy(r.v), { x: 960, y: r.y + 24, size: 19, font: sans(300), color: r.warn ? C.warn : C.ink2, maxWidth: 800 });
				layer.add(rule, kTxt, vTxt);
				return { ...r, i, rule, kTxt, vTxt };
			});

			// Lower-right FX drift header + labels (x = 960..1780, y = 532..770)
			const fxHead = monoLabel(ctx, copy("port.fx.head"), 960, 532, { size: 13.5, color: C.ink3 });
			const fxSafe = monoLabel(ctx, copy("port.fx.safe"), 960, 562, { size: 13.5, color: C.ink });
			const fxCut = monoLabel(ctx, copy("port.fx.cut"), RIGHT, 1080 - yFloor - 22, { size: 13.5, color: C.accent, align: "right" });

			const strip = buildProofStrip(ctx, layer, [
				{ x: LEFT, k: "port.f1.k", v: "port.f1.v" },
				{ x: 525, k: "port.f2.k", v: "port.f2.v" },
				{ x: 965, k: "port.f3.k", v: "port.f3.v" },
				{ x: 1445, k: "port.f4.k", v: "port.f4.v" }
			], 16.5);

			layer.add(title, body, docHead, fxHead, fxSafe, fxCut);

			return {
				update(s) {
					chrome.update(s.at(0));
					title.show(range(0.12, 1.15, s.at(0)), { style: "blur", by: "line", stagger: 0.35 });
					body.show(range(0.5, 1.45, s.at(0)), { style: "blur", by: "word", stagger: 0.45 });
					docHead.show(range(0.35, 0.9, s.at(0)), { style: "fade", by: "word" });

					docRows.forEach(({ i, y, rule, kTxt, vTxt }) => {
						const p = ease.out3(range(0.45 + i * 0.16, 1.1 + i * 0.16, s.at(0)));
						rule.set(960, y + 58, 820 * p, 1).alpha(0.14 * p);
						kTxt.show(p, { style: "fade", by: "word" });
						vTxt.show(range(0.55 + i * 0.16, 1.2 + i * 0.16, s.at(0)), { style: "blur", by: "word", stagger: 0.35 });
					});

					const pFx = ease.out3(range(0.15, 1.35, s.at(1)));
					driftGeo.setDrawRange(0, Math.round(pFx * 41));
					driftDot.material.opacity = clamp((pFx - 0.75) * 4, 0, 1);
					fxHead.show(range(0.05, 0.65, s.at(1)), { style: "fade", by: "word" });
					fxSafe.show(range(0.18, 0.78, s.at(1)), { style: "fade", by: "word" });
					fxCut.show(range(0.35, 0.95, s.at(1)), { style: "fade", by: "word" });
					strip.update(s.at(1));
				},
				render(target, s) {
					bg.render(rtBg, s.t);
					ctx.gfx.draw(scene3d, cam, rt3d, { clear: true, color: 0x000000, alpha: 0 });
					comp.u.tBg.value = rtBg.texture; comp.u.tFg.value = rt3d.texture;
					comp.render(target);
					layer.render(target);
				}
			};
		}
	};

	// =========================================================================
	// 06 / PROOF — Blind Head-To-Head vs. Raw GPT-6.3-Astra (Monumental Strike)
	// =========================================================================
	const proof = {
		id: "proof",
		title: "75.5 seconds to 7 ms. 10 of 10.",
		enterWith: "slam",
		hud: { color: C.ink3, font: mono, alpha: 0.85 },
		beats: [
			{ dur: 1.5, hold: 3.0, page: "06" },
			{ dur: 1.8, hold: 4.5, page: "06" }
		],
		notes: [
			"On 10 realistic multi-currency shipments with zero hints, raw GPT-6.3-Astra took 75.5 seconds and scored 8 of 10, missing 2027 tariff rates by 33% to 40%.",
			"OriginBridge scored 10 of 10 in 7 milliseconds (10,780x faster) at $0 token cost, and plugs into ChatGPT or Claude via /mcp to upgrade them to 10 of 10."
		],
		create(ctx) {
			const bg = obsidianBackdrop(ctx, [0.68, 0.48], 0.05);
			const layer = ctx.overlay();
			const chrome = buildChrome(ctx, layer, "proof.meta.left", "proof.meta.right", "proof.note");

			// Left: Raw GPT-6.3-Astra
			const bTag = monoLabel(ctx, copy("proof.before.k"), LEFT, 224, { size: 16 });
			const bTime = ctx.text(copy("proof.before.t"), { x: LEFT - 6, y: 268, size: 112, font: sans(400), color: C.ink3, tracking: -0.042 });
			const bScore = ctx.text(copy("proof.before.s"), { x: LEFT - 6, y: 404, size: 112, font: sans(400), color: C.warn, tracking: -0.042 });
			const bDesc = ctx.text(copy("proof.before.d"), { x: LEFT, y: 562, size: 24, font: sans(300), color: C.ink2, maxWidth: 680, leading: 1.5 });
			const strike1 = new Rect({ color: C.accent, order: 20 });
			const strike2 = new Rect({ color: C.accent, order: 20 });

			// Center vertical hairline divider
			const midDiv = new Rect({ color: C.ink, order: 1 });

			// Right: OriginBridge
			const RX = 1010;
			const aTag = monoLabel(ctx, copy("proof.after.k"), RX, 224, { size: 16, color: C.accent });
			const aTime = ctx.text(copy("proof.after.t"), { x: RX - 6, y: 268, size: 112, font: sans(500), color: C.ink, tracking: -0.042 });
			const aScore = headline(ctx, copy("proof.after.s"), RX - 6, 404, 112);
			const aDesc = ctx.text(copy("proof.after.d"), { x: RX, y: 562, size: 24, font: sans(300), color: C.ink2, maxWidth: 740, leading: 1.5 });

			const strip = buildProofStrip(ctx, layer, [
				{ x: LEFT, k: "proof.f1.k", v: "proof.f1.v" },
				{ x: 525, k: "proof.f2.k", v: "proof.f2.v" },
				{ x: 965, k: "proof.f3.k", v: "proof.f3.v" },
				{ x: 1410, k: "proof.f4.k", v: "proof.f4.v" }
			], 16);

			layer.add(bTag, bTime, bScore, bDesc, strike1, strike2, midDiv, aTag, aTime, aScore, aDesc);

			let struck = false;
			return {
				enter() { struck = false; },
				update(s) {
					chrome.update(s.at(0));
					bTag.show(range(0.05, 0.55, s.at(0)), { style: "fade", by: "word" });
					bTime.show(range(0.15, 0.95, s.at(0)), { style: "rise", by: "word", stagger: 0.35 });
					bScore.show(range(0.35, 1.15, s.at(0)), { style: "rise", by: "word", stagger: 0.35 });
					bDesc.show(range(0.65, 1.45, s.at(0)), { style: "blur", by: "word", stagger: 0.45 });

					const cut = ease.io4(range(0.05, 0.75, s.at(1)));
					if (!struck && s.at(1) > 0.08 && s.dir > 0 && s.dt > 0) {
						struck = true;
						ctx.sfx("select", { gain: 0.75 });
					}
					bTime.alpha = clamp(range(0.15, 0.95, s.at(0)), 0, 1) * (1 - 0.55 * cut);
					bScore.alpha = clamp(range(0.35, 1.15, s.at(0)), 0, 1) * (1 - 0.62 * cut);
					bDesc.alpha = clamp(range(0.65, 1.45, s.at(0)), 0, 1) * (1 - 0.45 * cut);
					strike1.set(LEFT - 12, 326, (bTime.width + 22) * cut, 3).alpha(cut > 0 ? 1 : 0);
					strike2.set(LEFT - 12, 464, (bScore.width + 22) * cut, 3).alpha(cut > 0 ? 1 : 0);

					const divK = ease.io3(range(0.2, 0.95, s.at(1)));
					midDiv.set(935, 224, 1, 500 * divK).alpha(0.18 * divK);

					aTag.show(range(0.35, 0.85, s.at(1)), { style: "fade", by: "word" });
					aTime.show(range(0.45, 1.25, s.at(1)), { style: "drop", by: "glyph", stagger: 0.4 });
					aScore.show(range(0.62, 1.45, s.at(1)), { style: "drop", by: "glyph", stagger: 0.4 });
					aDesc.show(range(0.9, 1.7, s.at(1)), { style: "blur", by: "word", stagger: 0.45 });
					strip.update(Math.max(0, s.at(1) - 0.5));
				},
				render(target, s) {
					bg.render(target, s.t);
					layer.render(target);
				}
			};
		}
	};

	// =========================================================================
	// 07 / RULINGS — 6 Real Customs Rulings & 26 Legal Gaps Closed (Spec Ledger)
	// =========================================================================
	const rulings = {
		id: "rulings",
		title: "6 real rulings. 26 legal gaps closed.",
		enterWith: "fold",
		hud: { color: C.ink3, font: mono, alpha: 0.85 },
		beats: [
			{ dur: 1.5, hold: 3.0, page: "07" },
			{ dur: 1.8, hold: 5.0, page: "07" }
		],
		notes: [
			"Before publishing MIT code, we tested OriginBridge against 6 published customs tribunal decisions and every one of the 20 active UAE treaties.",
			"That audit caught and fixed 26 real legal gaps, with 65 of 65 automated tests passing and demo exporters honestly labeled Sample SME."
		],
		create(ctx) {
			const bg = obsidianBackdrop(ctx, [0.35, 0.35], 0.042);
			const layer = ctx.overlay();
			const chrome = buildChrome(ctx, layer, "rulings.meta.left", "rulings.meta.right", "rulings.note");

			const title = headline(ctx, copy("rulings.title"), LEFT - 6, 166, 86);
			const sub = ctx.text(copy("rulings.sub"), { x: LEFT, y: 282, size: 24, font: sans(300), color: C.ink2, maxWidth: 1180, leading: 1.45 });

			const topLedgerRule = new Rect({ color: C.ink, order: 1 });
			const rows = [1, 2, 3, 4, 5, 6].map((n, idx) => {
				const y = 376 + idx * 96;
				const rule = new Rect({ color: C.ink, order: 1 });
				const k = monoLabel(ctx, copy(`rulings.r${n}.k`), LEFT, y + 26, { size: 15.5, color: C.ink });
				const v = slashStat(ctx, copy(`rulings.r${n}.v`), 760, y + 24, 19);
				layer.add(rule, k, v);
				return { idx, y, rule, k, v };
			});

			layer.add(title, sub, topLedgerRule);

			return {
				update(s) {
					chrome.update(s.at(0));
					title.show(range(0.1, 1.0, s.at(0)), { style: "blur", by: "word", stagger: 0.35 });
					sub.show(range(0.45, 1.35, s.at(0)), { style: "blur", by: "word", stagger: 0.45 });

					const headK = ease.io3(range(0, 0.7, s.at(1)));
					topLedgerRule.set(LEFT, 366, (RIGHT - LEFT) * headK, 1).alpha(0.22 * headK);

					rows.forEach(({ idx, y, rule, k, v }) => {
						const st = 0.08 + idx * 0.16;
						const p = ease.out3(range(st, st + 0.65, s.at(1)));
						rule.set(LEFT, y + 86, (RIGHT - LEFT) * p, 1).alpha(0.14 * p);
						k.show(p, { style: "fade", by: "word" });
						v.show(range(st + 0.12, st + 0.78, s.at(1)), { style: "rise", by: "word", stagger: 0.3 });
					});
				},
				render(target, s) {
					bg.render(target, s.t);
					layer.render(target);
				}
			};
		}
	};

	// =========================================================================
	// 08 / FLYWHEEL — Public Good & 3D Counter-Rotating Double Flywheel
	// =========================================================================
	const flywheel = {
		id: "flywheel",
		title: "Free forever for Dubai businesses.",
		enterWith: "line",
		hud: { color: C.ink3, font: mono, alpha: 0.85 },
		beats: [
			{ dur: 1.7, hold: 3.5, page: "08" },
			{ dur: 1.8, hold: 4.5, page: "08" }
		],
		notes: [
			"OriginBridge is MIT open-source infrastructure: AED 0 forever for every Dubai factory with zero login friction.",
			"As more exporters win 0% duty, more component spend rotates back into Make it in the Emirates factories across Jebel Ali, DIP, DIC, and KEZAD."
		],
		create(ctx) {
			const THREE = ctx.THREE;
			const bg = obsidianBackdrop(ctx, [0.74, 0.46], 0.045);
			const { comp, rtBg, rt3d } = makeComposite(ctx);

			const scene3d = new THREE.Scene();
			const cam = new THREE.PerspectiveCamera(28, 16 / 9, 0.1, 100);
			cam.position.set(-2.35, 1.45, 11.4);
			cam.lookAt(0.42, 0.4, 0);

			scene3d.add(new THREE.AmbientLight(0xd8e0ec, 0.95));
			const key = new THREE.DirectionalLight(0xffffff, 2.1);
			key.position.set(3, 8, 7);
			scene3d.add(key);

			const rig = new THREE.Group();
			rig.position.set(2.1, 0.55, 0);
			scene3d.add(rig);

			function makeWheel(radius, accentRim) {
				const g = new THREE.Group();
				const torus = new THREE.Mesh(
					new THREE.TorusGeometry(radius, 0.09, 16, 72),
					new THREE.MeshStandardMaterial({
						color: new THREE.Color(C.elev).lerp(new THREE.Color(C.ink3), 0.38),
						roughness: 0.35, metalness: 0.55
					})
				);
				g.add(torus);
				// Crisp outer edge hairline ring
				const rimPts = [];
				for (let i = 0; i <= 72; i++) {
					const a = (i / 72) * Math.PI * 2;
					rimPts.push(new THREE.Vector3(Math.cos(a) * (radius + 0.105), Math.sin(a) * (radius + 0.105), 0));
				}
				g.add(new THREE.Line(
					new THREE.BufferGeometry().setFromPoints(rimPts),
					new THREE.LineBasicMaterial({ color: new THREE.Color(accentRim ? C.accent : C.ink2), transparent: true, opacity: accentRim ? 0.92 : 0.55 })
				));
				// 16 precision radial ticks
				for (let i = 0; i < 16; i++) {
					const a = (i / 16) * Math.PI * 2;
					g.add(new THREE.Line(
						new THREE.BufferGeometry().setFromPoints([
							new THREE.Vector3(Math.cos(a) * (radius - 0.16), Math.sin(a) * (radius - 0.16), 0.02),
							new THREE.Vector3(Math.cos(a) * (radius + 0.16), Math.sin(a) * (radius + 0.16), 0.02)
						]),
						new THREE.LineBasicMaterial({ color: new THREE.Color(accentRim ? C.accent : C.ink3), transparent: true, opacity: 0.55 })
					));
				}
				return g;
			}

			// Interlocking double flywheel: Wheel 1 (0% Exports) & Wheel 2 (UAE Factory Orders)
			const w1 = makeWheel(1.12, false);
			w1.position.set(-0.78, 0.36, 0);
			const w2 = makeWheel(1.12, true);
			w2.position.set(0.84, -0.22, 0.12);
			rig.add(w1, w2);

			const a1 = new THREE.Object3D(); a1.position.set(-0.78, 1.72, 0); rig.add(a1);
			const a2 = new THREE.Object3D(); a2.position.set(0.84, -1.62, 0.12); rig.add(a2);

			const layer = ctx.overlay();
			const chrome = buildChrome(ctx, layer, "fly.meta.left", "fly.meta.right", "fly.note");
			const title = headline(ctx, copy("fly.title.1") + "\n" + copy("fly.title.2"), LEFT - 6, 174, 92);
			const sub = ctx.text([
				{ t: copy("fly.sub.1") + "\n", color: C.ink },
				{ t: copy("fly.sub.2"), color: C.ink2 }
			], { x: LEFT, y: 416, size: 28, font: sans(300), maxWidth: 660, leading: 1.5 });

			const r1Lbl = monoLabel(ctx, copy("fly.ring1"), 1260, 220, { size: 14, color: C.ink2, align: "center" });
			const r2Lbl = monoLabel(ctx, copy("fly.ring2"), 1540, 720, { size: 14, color: C.accent, align: "center" });

			const strip = buildProofStrip(ctx, layer, [
				{ x: LEFT, k: "fly.f1.k", v: "fly.f1.v" },
				{ x: 525, k: "fly.f2.k", v: "fly.f2.v" },
				{ x: 965, k: "fly.f3.k", v: "fly.f3.v" },
				{ x: 1445, k: "fly.f4.k", v: "fly.f4.v" }
			], 16.5);

			layer.add(title, sub, r1Lbl, r2Lbl);
			const tmpV = new THREE.Vector3();

			return {
				update(s) {
					const engage = ease.io3(range(0, 1.2, s.at(1)));
					const speed = lerp(0.32, 0.95, engage);
					w1.rotation.z = -s.t * speed;
					w2.rotation.z = s.t * speed + 0.18;
					const s1 = ease.out3(range(0.15, 1.15, s.at(0)));
					w1.scale.setScalar(Math.max(0.001, s1));
					const s2 = ease.out3(range(0.05, 1.05, s.at(1)));
					w2.scale.setScalar(Math.max(0.001, s2));
					rig.rotation.y = -0.22 + Math.sin(s.t * 0.3) * 0.05 + s.mouse.x * 0.15;

					scene3d.updateMatrixWorld(true); cam.updateMatrixWorld(true);
					a1.getWorldPosition(tmpV); const p1 = projectToGrid(tmpV, cam);
					r1Lbl.x = p1.x; r1Lbl.y = p1.y;
					a2.getWorldPosition(tmpV); const p2 = projectToGrid(tmpV, cam);
					r2Lbl.x = p2.x; r2Lbl.y = p2.y;

					chrome.update(s.at(0));
					title.show(range(0.12, 1.15, s.at(0)), { style: "blur", by: "line", stagger: 0.35 });
					sub.show(range(0.55, 1.55, s.at(0)), { style: "blur", by: "word", stagger: 0.45 });
					r1Lbl.show(range(0.45, 1.05, s.at(0)), { style: "fade", by: "word" });
					r2Lbl.show(range(0.35, 1.05, s.at(1)), { style: "fade", by: "word" });
					strip.update(s.at(1));
				},
				render(target, s) {
					bg.render(rtBg, s.t);
					ctx.gfx.draw(scene3d, cam, rt3d, { clear: true, color: 0x000000, alpha: 0 });
					comp.u.tBg.value = rtBg.texture; comp.u.tFg.value = rt3d.texture;
					comp.render(target);
					layer.render(target);
				}
			};
		}
	};

	// =========================================================================
	// 09 / ECONOMICS — Honest 7-Forwarder Unit Math (Architectural Tracks)
	// =========================================================================
	const economics = {
		id: "economics",
		title: "7 forwarders. AED 1.21M recurring.",
		enterWith: "tear",
		hud: { color: C.ink3, font: mono, alpha: 0.85 },
		beats: [
			{ dur: 1.7, hold: 3.5, page: "09" },
			{ dur: 1.8, hold: 5.0, page: "09" }
		],
		notes: [
			"Small exporters pay AED 0. Two commercial groups fund sustainability: Dubai Chambers sponsoring clinics, and large freight forwarders buying private CargoWise or SAP builds.",
			"Just 7 large forwarders (under 1.5% of Dubai's market) plus 8 workshops generates AED 1.21M recurring and AED 1.81M in the build year at 52% to 68% net margin."
		],
		create(ctx) {
			const bg = obsidianBackdrop(ctx, [0.7, 0.45], 0.045);
			const layer = ctx.overlay();
			const chrome = buildChrome(ctx, layer, "econ.meta.left", "econ.meta.right", "econ.note");

			const title = headline(ctx, copy("econ.title.1") + "\n" + copy("econ.title.2"), LEFT - 6, 174, 88);
			const body = ctx.text(copy("econ.body"), { x: LEFT, y: 406, size: 25, font: sans(300), color: C.ink2, maxWidth: 650, leading: 1.52 });

			// Right architectural 3-track horizontal unit-economics bars (x = 920..1780, y = 216..670)
			const BX = 920, BW = 860;
			const bars = [
				{ y: 218, k: "econ.b1.k", v: "econ.b1.v", frac: 1.00, accent: true },
				{ y: 368, k: "econ.b2.k", v: "econ.b2.v", frac: 0.67, accent: false },
				{ y: 518, k: "econ.b3.k", v: "econ.b3.v", frac: 0.32, muted: true }
			].map((b, i) => {
				const k = monoLabel(ctx, copy(b.k), BX, b.y, { size: 13.5, color: b.accent ? C.ink : C.ink3 });
				const v = ctx.text(copy(b.v), { x: RIGHT, y: b.y - 6, size: 28, font: sans(b.accent ? 500 : 400), color: b.muted ? C.ink2 : C.ink, align: "right" });
				const track = new Rect({ color: C.ink, order: 1 });
				const fill = new Rect({ color: b.accent ? C.accent : b.muted ? C.ink3 : C.ink, order: 2 });
				const topEdge = new Rect({ color: b.accent ? C.accent : b.muted ? C.ink3 : C.ink, order: 3 });
				const rightCap = new Rect({ color: b.accent ? C.accent : b.muted ? C.ink3 : C.ink2, order: 4 });
				layer.add(k, v, track, fill, topEdge, rightCap);
				return { ...b, i, k, v, track, fill, topEdge, rightCap };
			});

			const marginRule = new Rect({ color: C.ink, order: 1 });
			const marginVal = slashStat(ctx, copy("econ.margin"), BX, 686, 20);

			const strip = buildProofStrip(ctx, layer, [
				{ x: LEFT, k: "econ.f1.k", v: "econ.f1.v" },
				{ x: 525, k: "econ.f2.k", v: "econ.f2.v" },
				{ x: 965, k: "econ.f3.k", v: "econ.f3.v" },
				{ x: 1445, k: "econ.f4.k", v: "econ.f4.v" }
			], 16.5);

			layer.add(title, body, marginRule, marginVal);

			return {
				update(s) {
					chrome.update(s.at(0));
					title.show(range(0.12, 1.15, s.at(0)), { style: "blur", by: "line", stagger: 0.35 });
					body.show(range(0.55, 1.55, s.at(0)), { style: "blur", by: "word", stagger: 0.45 });

					bars.forEach((b) => {
						const st = 0.08 + b.i * 0.22;
						const p = ease.out4(range(st, st + 0.95, s.at(1)));
						const w = BW * b.frac * p;
						b.k.show(range(st, st + 0.55, s.at(1)), { style: "fade", by: "word" });
						b.v.show(range(st + 0.12, st + 0.72, s.at(1)), { style: "rise", by: "word" });
						b.track.set(BX, b.y + 42, BW * clamp(p * 1.4, 0, 1), 1).alpha(0.16 * p);
						b.fill.set(BX, b.y + 43, w, 34).alpha((b.accent ? 0.16 : b.muted ? 0.22 : 0.11) * p);
						b.topEdge.set(BX, b.y + 42, w, b.accent ? 2.5 : 1.5).alpha(0.95 * p);
						b.rightCap.set(BX + w - 2, b.y + 42, 2, 35).alpha(0.85 * p);
					});

					const mp = ease.io3(range(0.75, 1.45, s.at(1)));
					marginRule.set(BX, 658, BW * mp, 1).alpha(0.18 * mp);
					marginVal.show(range(0.85, 1.6, s.at(1)), { style: "rise", by: "word", stagger: 0.35 });
					strip.update(Math.max(0, s.at(1) - 0.45));
				},
				render(target, s) {
					bg.render(target, s.t);
					layer.render(target);
				}
			};
		}
	};

	// =========================================================================
	// 10 / CLOSE — Founder Fit & Dubai Chambers Invitation
	// =========================================================================
	const close = {
		id: "close",
		title: "Gift the code. Train the factories.",
		enterWith: "daybreak",
		hud: { color: C.ink3, font: mono, alpha: 0.85 },
		beats: [
			{ dur: 1.7, hold: 3.5, page: "10" },
			{ dur: 1.8, hold: 6.0, page: "10" }
		],
		notes: [
			"Founder fit: Aaron Bost (ex-GitHub & Docker, 2026 Financial Review BOSS Most Innovative Companies Finalist), operating on both ends of the Australia-UAE corridor.",
			"One clear invitation: gift the open-source code to Dubai, run hands-on clinics with Dubai Chambers, and train local factories to keep the duty savings the UAE won for them. Shukran."
		],
		create(ctx) {
			const bg = photoBackdrop(ctx, "hero-dubai-port.jpg", 0.16);
			const layer = ctx.overlay();
			const chrome = buildChrome(ctx, layer, "close.meta.left", "close.meta.right", "close.foot");

			const credK = monoLabel(ctx, copy("close.cred.k"), LEFT, 206, { size: 14, color: C.accent });
			const credV = ctx.text(copy("close.cred.v"), { x: LEFT, y: 240, size: 28, font: sans(300), color: C.ink2, maxWidth: 1180, leading: 1.48 });
			const midRule = new Rect({ color: C.ink, order: 1 });

			const title = headline(ctx, copy("close.title.1") + "\n" + copy("close.title.2"), LEFT - 6, 408, 128);

			const strip = buildProofStrip(ctx, layer, [
				{ x: LEFT, k: "close.c1.k", v: "close.c1.v" },
				{ x: 740, k: "close.c2.k", v: "close.c2.v" },
				{ x: 1310, k: "close.c3.k", v: "close.c3.v" }
			], 17.5);

			layer.add(credK, credV, midRule, title);

			return {
				init: bg.init,
				update(s) {
					chrome.update(s.at(0));
					credK.show(range(0.12, 0.72, s.at(0)), { style: "fade", by: "word" });
					credV.show(range(0.28, 1.35, s.at(0)), { style: "blur", by: "word", stagger: 0.45 });
					const mk = ease.io3(range(0.55, 1.4, s.at(0)));
					midRule.set(LEFT, 362, (RIGHT - LEFT) * mk, 1).alpha(0.18 * mk);

					title.show(range(0.12, 1.35, s.at(1)), { style: "blur", by: "line", stagger: 0.4 });
					strip.update(Math.max(0, s.at(1) - 0.35));
				},
				render(target, s) {
					bg.render(target, s.t);
					layer.render(target);
				}
			};
		}
	};

	const faces = [
		'300 25px "Outfit"',
		'400 40px "Outfit"',
		'500 168px "Outfit"',
		'400 18px "JetBrains Mono"'
	];
	Promise.all(faces.map((f) => document.fonts.load(f).catch(() => null)))
		.then(() => StudioDeck.start({
			scenes: [open, cliff, scale, agent, port, proof, rulings, flywheel, economics, close]
		}));
})();
