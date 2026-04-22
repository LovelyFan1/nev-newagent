/* global THREE */
(function () {
  'use strict';

  function clamp(n, min, max) {
    return Math.max(min, Math.min(max, n));
  }

  function prefersReducedMotion() {
    try {
      return window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    } catch (_) {
      return false;
    }
  }

  function isMobileLike() {
    return (
      window.innerWidth <= 900 ||
      /Mobi|Android|iPhone|iPad|iPod|HarmonyOS|Windows Phone/i.test(navigator.userAgent || '')
    );
  }

  function pickQuality() {
    const reduced = prefersReducedMotion();
    if (reduced) return { factor: 0.0, animate: false, reduced: true };
    const cores = typeof navigator.hardwareConcurrency === 'number' ? navigator.hardwareConcurrency : 4;
    const dpr = typeof window.devicePixelRatio === 'number' ? window.devicePixelRatio : 1;
    let factor = 1.0;
    if (isMobileLike()) factor *= 0.55;
    if (dpr >= 2) factor *= 0.75;
    if (cores <= 4) factor *= 0.75;
    return { factor: clamp(factor, 0.35, 1.0), animate: true, reduced: false };
  }

  function createGalaxyBackground() {
    const canvas = document.createElement('canvas');
    canvas.width = 2048;
    canvas.height = 1024;
    const ctx = canvas.getContext('2d');
    const grad = ctx.createRadialGradient(1100, 520, 60, 1100, 520, 1200);
    grad.addColorStop(0, '#0a0a12');
    grad.addColorStop(0.45, '#040409');
    grad.addColorStop(1, '#000000');
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    for (let i = 0; i < 4500; i++) {
      const x = Math.random() * canvas.width;
      const y = Math.random() * canvas.height;
      const a = Math.random() * 0.035;
      ctx.fillStyle = 'rgba(255,220,160,' + a.toFixed(4) + ')';
      ctx.fillRect(x, y, 2, 2);
    }
    for (let i = 0; i < 2600; i++) {
      const x = Math.random() * canvas.width;
      const y = Math.random() * canvas.height;
      const alpha = 0.10 + Math.random() * 0.35;
      ctx.fillStyle = 'rgba(255,255,255,' + alpha.toFixed(4) + ')';
      ctx.fillRect(x, y, 1, 1);
    }
    for (let i = 0; i < 260; i++) {
      const x = Math.random() * canvas.width;
      const y = Math.random() * canvas.height;
      const size = 0.6 + Math.random() * 1.8;
      const warm = Math.random() < 0.22;
      const alpha = 0.35 + Math.random() * 0.55;
      ctx.fillStyle = warm
        ? 'rgba(255,240,200,' + alpha.toFixed(4) + ')'
        : 'rgba(255,255,255,' + alpha.toFixed(4) + ')';
      ctx.beginPath();
      ctx.arc(x, y, size, 0, Math.PI * 2);
      ctx.fill();
    }
    return { texture: new THREE.CanvasTexture(canvas) };
  }

  function createParticleTexture() {
    const canvas = document.createElement('canvas');
    canvas.width = 128;
    canvas.height = 128;
    const ctx = canvas.getContext('2d');
    const g = ctx.createRadialGradient(64, 64, 0, 64, 64, 64);
    g.addColorStop(0, 'rgba(255,255,255,1)');
    g.addColorStop(1, 'rgba(255,200,120,0)');
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, 128, 128);
    return new THREE.CanvasTexture(canvas);
  }

  function Galaxy() {
    this.scene = null;
    this.camera = null;
    this.renderer = null;
    this.rootGroup = null;
    this.planet = null;
    this.ring = null;
    this.halo1 = null;
    this.halo2 = null;
    this.isDown = false;
    this.rotX = 0.35;
    this.rotY = 0.6;
    this.appState = 'idle';
    this.targetScale = 1;
    this.currentScale = 1;
    this.fade = 1;
    this._raf = null;
    this._running = false;
    this._reduced = false;
  }

  Galaxy.prototype.init = function init() {
    if (!window.THREE) throw new Error('THREE 未加载');
    const q = pickQuality();
    this._reduced = q.reduced;
    this.scene = new THREE.Scene();
    this.scene.background = createGalaxyBackground().texture;
    this.camera = new THREE.PerspectiveCamera(60, innerWidth / innerHeight, 0.1, 1000);
    this.camera.position.set(0, 0.8, 6);
    this.renderer = new THREE.WebGLRenderer({ antialias: true });
    this.renderer.setSize(innerWidth, innerHeight);
    const dpr = typeof window.devicePixelRatio === 'number' ? window.devicePixelRatio : 1;
    this.renderer.setPixelRatio(clamp(dpr, 1, 1.6));
    document.body.appendChild(this.renderer.domElement);
    this.rootGroup = new THREE.Group();
    this.rootGroup.position.set(-1.2, 0.8, 0);
    this.scene.add(this.rootGroup);
    const texture = createParticleTexture();
    const factor = q.factor;
    const planetCount = Math.floor(120000 * factor);
    const ringCount = Math.floor(160000 * factor);
    const haloCount = Math.floor(12000 * factor);

    if (planetCount > 0) {
      const pos = new Float32Array(planetCount * 3);
      for (let i = 0; i < planetCount; i++) {
        const u = Math.random();
        const v = Math.random();
        const theta = 2 * Math.PI * u;
        const phi = Math.acos(2 * v - 1);
        const r = 1.18 + Math.random() * 0.04;
        pos[i * 3] = r * Math.sin(phi) * Math.cos(theta);
        pos[i * 3 + 1] = r * Math.sin(phi) * Math.sin(theta);
        pos[i * 3 + 2] = r * Math.cos(phi);
      }
      const geo = new THREE.BufferGeometry();
      geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
      const mat = new THREE.PointsMaterial({ size: 0.01, map: texture, color: 0xffd7a8, transparent: true, opacity: 0.95, blending: THREE.AdditiveBlending, depthWrite: false });
      this.planet = new THREE.Points(geo, mat);
      this.rootGroup.add(this.planet);
    }

    if (ringCount > 0) {
      const rpos = new Float32Array(ringCount * 3);
      for (let i = 0; i < ringCount; i++) {
        const a = Math.random() * Math.PI * 2;
        const radius = 1.7 + Math.pow(Math.random(), 1.4) * 1.8;
        rpos[i * 3] = Math.cos(a) * radius;
        rpos[i * 3 + 1] = (Math.random() - 0.5) * 0.06;
        rpos[i * 3 + 2] = Math.sin(a) * radius;
      }
      const rg = new THREE.BufferGeometry();
      rg.setAttribute('position', new THREE.BufferAttribute(rpos, 3));
      this.ring = new THREE.Points(rg, new THREE.PointsMaterial({ size: 0.012, map: texture, color: 0xf5d6a0, transparent: true, opacity: 0.55, blending: THREE.AdditiveBlending, depthWrite: false }));
      this.ring.rotation.x = 0.55;
      this.rootGroup.add(this.ring);
    }

    const createHalo = (radius, opacity, scaleY) => {
      if (haloCount <= 0) return null;
      const pos = new Float32Array(haloCount * 3);
      for (let i = 0; i < haloCount; i++) {
        const a = Math.random() * Math.PI * 2;
        const r = radius + Math.random() * 0.2;
        pos[i * 3] = Math.cos(a) * r;
        pos[i * 3 + 1] = (Math.random() - 0.5) * scaleY;
        pos[i * 3 + 2] = Math.sin(a) * r;
      }
      const geo = new THREE.BufferGeometry();
      geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
      return new THREE.Points(geo, new THREE.PointsMaterial({ size: 0.03, map: texture, color: 0xffe2b8, transparent: true, opacity: opacity, blending: THREE.AdditiveBlending, depthWrite: false }));
    };

    this.halo1 = createHalo(2.2, 0.18, 0.05);
    this.halo2 = createHalo(2.6, 0.08, 0.15);
    if (this.halo1) {
      this.halo1.rotation.x = 0.55;
      this.rootGroup.add(this.halo1);
    }
    if (this.halo2) {
      this.halo2.rotation.x = 0.55;
      this.rootGroup.add(this.halo2);
    }

    window.addEventListener('mousedown', () => { this.isDown = true; });
    window.addEventListener('mouseup', () => { this.isDown = false; });
    window.addEventListener('mousemove', (e) => { if (!this.isDown) return; this.rotY += (e.movementX || 0) * 0.005; this.rotX += (e.movementY || 0) * 0.005; });
    window.addEventListener('resize', () => {
      this.camera.aspect = innerWidth / innerHeight;
      this.camera.updateProjectionMatrix();
      this.renderer.setSize(innerWidth, innerHeight);
    });
    document.addEventListener('visibilitychange', () => {
      if (document.hidden) this.stop();
      else this.start();
    });
    if (q.animate) this.start();
    else this.renderOnce();
  };

  Galaxy.prototype.renderOnce = function renderOnce() {
    if (!this.renderer) return;
    this.rootGroup.rotation.x = this.rotX;
    this.rootGroup.rotation.y = this.rotY;
    this.renderer.render(this.scene, this.camera);
  };

  Galaxy.prototype.start = function start() {
    if (this._running || this._reduced) return;
    this._running = true;
    const tick = () => {
      if (!this._running) return;
      this._raf = requestAnimationFrame(tick);
      this._animateFrame();
    };
    this._raf = requestAnimationFrame(tick);
  };

  Galaxy.prototype.stop = function stop() {
    this._running = false;
    if (this._raf) cancelAnimationFrame(this._raf);
    this._raf = null;
  };

  Galaxy.prototype._animateFrame = function _animateFrame() {
    if (!this.rootGroup) return;
    this.rootGroup.rotation.x = this.rotX;
    this.rootGroup.rotation.y = this.rotY;
    if (this.planet) this.planet.rotation.y += 0.0004;
    if (this.ring) this.ring.rotation.y += 0.0012;
    if (this.halo1) this.halo1.rotation.y += 0.0006;
    if (this.halo2) this.halo2.rotation.y += 0.0004;
    this.currentScale += (this.targetScale - this.currentScale) * 0.003;
    this.rootGroup.scale.set(this.currentScale, this.currentScale, this.currentScale);
    if (this.appState === 'loading' && this.planet) this.planet.rotation.y += 0.002;
    if (this.appState === 'done' && this.planet) {
      this.fade -= 0.02;
      if (this.planet.material) this.planet.material.opacity = this.fade;
      if (this.ring && this.ring.material) this.ring.material.opacity = this.fade * 0.6;
      if (this.halo1 && this.halo1.material) this.halo1.material.opacity = this.fade * 0.4;
      if (this.halo2 && this.halo2.material) this.halo2.material.opacity = this.fade * 0.2;
    }
    this.renderer.render(this.scene, this.camera);
  };

  Galaxy.prototype.setLoading = function setLoading() { this.appState = 'loading'; this.targetScale = 0.25; };
  Galaxy.prototype.setDone = function setDone() { this.appState = 'done'; this.targetScale = 0; };
  Galaxy.prototype.restoreVisuals = function restoreVisuals() {
    this.appState = 'idle';
    this.targetScale = 1;
    this.fade = 1;
    if (this.planet && this.planet.material) this.planet.material.opacity = 0.95;
    if (this.ring && this.ring.material) this.ring.material.opacity = 0.55;
    if (this.halo1 && this.halo1.material) this.halo1.material.opacity = 0.18;
    if (this.halo2 && this.halo2.material) this.halo2.material.opacity = 0.08;
  };

  window.GalaxyBackground = {
    create: function () {
      const g = new Galaxy();
      g.init();
      return g;
    },
  };
})();
