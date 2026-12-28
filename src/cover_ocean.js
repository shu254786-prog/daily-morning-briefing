(function (root) {
  const VERT = [
    "attribute vec2 a_pos;",
    "void main() { gl_Position = vec4(a_pos, 0.0, 1.0); }"
  ].join("\n");

  const FRAG = [
    "precision highp float;",
    "uniform vec2 uRes;",
    "uniform float uTime;",
    "uniform float uDive;",
    "uniform float uReduced;",
    "",
    "float hash(vec2 p) {",
    "  return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453123);",
    "}",
    "float noise(vec2 p) {",
    "  vec2 i = floor(p);",
    "  vec2 f = fract(p);",
    "  f = f * f * (3.0 - 2.0 * f);",
    "  return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), f.x), f.y);",
    "}",
    "float fbm(vec2 p) {",
    "  float v = 0.0;",
    "  float a = 0.5;",
    "  for (int i = 0; i < 5; i++) {",
    "    v += a * noise(p);",
    "    p = p * 2.07 + vec2(1.7, 9.2);",
    "    a *= 0.5;",
    "  }",
    "  return v;",
    "}",
    "",
    "vec3 underwater(vec2 uv, float t, float depth) {",
    "  float d = clamp(depth, 0.0, 1.0);",
    "  vec3 near = vec3(0.07, 0.28, 0.34);",
    "  vec3 farc = vec3(0.01, 0.06, 0.10);",
    "  vec3 col = mix(near, farc, smoothstep(0.0, 1.0, d));",
    "  float ripple = fbm(uv * vec2(2.4, 1.5) + vec2(t * 0.04, t * 0.02));",
    "  col += vec3(0.10, 0.28, 0.32) * (ripple - 0.45) * 0.18 * (1.0 - d);",
    "  float shafts = pow(max(uv.y, 0.0), 1.6) * (1.0 - d);",
    "  col += vec3(0.22, 0.48, 0.52) * shafts * 0.22;",
    "  float surface = pow(uv.y, 2.4) * (1.0 - d * 0.35);",
    "  col = mix(col, vec3(0.16, 0.42, 0.48), surface * 0.35);",
    "  return col;",
    "}",
    "",
    "void main() {",
    "  vec2 uv = gl_FragCoord.xy / uRes;",
    "  float dive = clamp(uDive, 0.0, 1.0);",
    "  float t = uTime * (uReduced > 0.5 ? 0.0 : 1.0);",
    "  float line = mix(-0.06, 1.14, smoothstep(0.0, 0.82, dive));",
    "  float chop = (fbm(vec2(uv.x * 9.0, t * 0.28)) - 0.5) * 0.02;",
    "  float w = 1.0 - smoothstep(line - 0.02, line + 0.012, uv.y + chop);",
    "  if (w < 0.004) {",
    "    gl_FragColor = vec4(0.0);",
    "    return;",
    "  }",
    "  float depth = clamp((dive - 0.12) / 0.88, 0.0, 1.0);",
    "  vec3 col = underwater(uv, t, depth);",
    "  float foam = 1.0 - smoothstep(0.0, 0.03, abs(uv.y + chop - line));",
    "  col = mix(col, vec3(0.82, 0.94, 0.98), foam * 0.5 * w);",
    "  float alpha = w * mix(0.28, 0.94, depth);",
    "  gl_FragColor = vec4(col, alpha);",
    "}"
  ].join("\n");

  function compile(gl, type, src) {
    const sh = gl.createShader(type);
    gl.shaderSource(sh, src);
    gl.compileShader(sh);
    if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) {
      throw new Error(gl.getShaderInfoLog(sh) || "shader compile failed");
    }
    return sh;
  }

  function mount(canvas, options) {
    if (!canvas) return null;
    const opts = options || {};
    const gl = canvas.getContext("webgl", {
      alpha: true,
      antialias: false,
      depth: false,
      stencil: false,
      premultipliedAlpha: false,
      powerPreference: "high-performance",
    });
    if (!gl) return null;

    const vs = compile(gl, gl.VERTEX_SHADER, VERT);
    const fs = compile(gl, gl.FRAGMENT_SHADER, FRAG);
    const prog = gl.createProgram();
    gl.attachShader(prog, vs);
    gl.attachShader(prog, fs);
    gl.bindAttribLocation(prog, 0, "a_pos");
    gl.linkProgram(prog);
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) {
      throw new Error(gl.getProgramInfoLog(prog) || "program link failed");
    }
    const buf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);

    const locRes = gl.getUniformLocation(prog, "uRes");
    const locTime = gl.getUniformLocation(prog, "uTime");
    const locDive = gl.getUniformLocation(prog, "uDive");
    const locReduced = gl.getUniformLocation(prog, "uReduced");

    let dive = 0;
    let raf = 0;
    let alive = true;
    const t0 = performance.now();

    function resize() {
      const dpr = Math.min(1.6, window.devicePixelRatio || 1);
      const w = Math.max(2, Math.floor(canvas.clientWidth * dpr));
      const h = Math.max(2, Math.floor(canvas.clientHeight * dpr));
      if (canvas.width !== w || canvas.height !== h) {
        canvas.width = w;
        canvas.height = h;
      }
    }

    function frame(now) {
      if (!alive) return;
      raf = requestAnimationFrame(frame);
      if (typeof opts.getDive === "function") dive = opts.getDive();
      resize();
      gl.viewport(0, 0, canvas.width, canvas.height);
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
      gl.clearColor(0, 0, 0, 0);
      gl.clear(gl.COLOR_BUFFER_BIT);
      gl.useProgram(prog);
      gl.bindBuffer(gl.ARRAY_BUFFER, buf);
      gl.enableVertexAttribArray(0);
      gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
      gl.uniform2f(locRes, canvas.width, canvas.height);
      gl.uniform1f(locTime, (now - t0) * 0.001);
      gl.uniform1f(locDive, dive);
      gl.uniform1f(locReduced, opts.reducedMotion ? 1 : 0);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
    }

    resize();
    raf = requestAnimationFrame(frame);

    return {
      setDive: function (v) { dive = Math.max(0, Math.min(1, v)); },
      resize: resize,
      destroy: function () {
        alive = false;
        if (raf) cancelAnimationFrame(raf);
        try { gl.getExtension("WEBGL_lose_context") && gl.getExtension("WEBGL_lose_context").loseContext(); } catch (err) {}
      }
    };
  }

  root.CoverOcean = { mount: mount };
})(window);
