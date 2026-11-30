//! Tokens, easing, the spring camera and drawing helpers shared by every scene.
use fframes::Svgr;

pub const FPS: f32 = 60.;
pub const W: f32 = 1920.;
pub const H: f32 = 1080.;

// The Google stage look, measured from the reference at 1920 x 1080.
pub const INK: &str = "#1F1F1F";
pub const INK2: &str = "#444746";
pub const GREY: &str = "#676767";
pub const FRAME: &str = "#252525";
pub const BLUE: &str = "#4285F4";
pub const RED: &str = "#EA4335";
pub const YELLOW: &str = "#FBBC04";
pub const GREEN: &str = "#34A853";
pub const HEADLINE: &str = "#0F8AF4";
pub const FLOW_BLUE: &str = "#3A86FA";
pub const CHECK: &str = "#34A853";

pub const SANS: &str = "Google Sans";
pub const MONO: &str = "Google Sans Code";

// ---------- easing ----------

pub fn clamp01(x: f32) -> f32 {
    x.clamp(0., 1.)
}

/// Linear progress of `t` through `a..b`, clamped to 0..1.
pub fn ramp(t: f32, a: f32, b: f32) -> f32 {
    if b <= a {
        return if t >= b { 1. } else { 0. };
    }
    clamp01((t - a) / (b - a))
}

pub fn lerp(a: f32, b: f32, t: f32) -> f32 {
    a + (b - a) * t
}

pub fn out3(x: f32) -> f32 {
    1. - (1. - clamp01(x)).powi(3)
}

pub fn inout2(x: f32) -> f32 {
    let x = clamp01(x);
    if x < 0.5 { 2. * x * x } else { 1. - (-2. * x + 2.).powi(2) / 2. }
}

pub fn inout3(x: f32) -> f32 {
    let x = clamp01(x);
    if x < 0.5 { 4. * x * x * x } else { 1. - (-2. * x + 2.).powi(3) / 2. }
}

/// A fade in place over `dur` from `at` (the reference's builds: ~0.2 s, no movement).
pub fn fade(t: f32, at: f32, dur: f32) -> f32 {
    out3(ramp(t, at, at + dur))
}

// ---------- the camera ----------

/// A view of the scene: the world point at the centre of the frame, and the zoom.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct View {
    pub x: f32,
    pub y: f32,
    pub zoom: f32,
}

impl View {
    pub const fn new(x: f32, y: f32, zoom: f32) -> Self {
        View { x, y, zoom }
    }

    /// The SVG transform that puts this view on the frame.
    pub fn transform(&self) -> String {
        format!("translate({} {}) scale({:.5}) translate({:.3} {:.3})", W / 2., H / 2., self.zoom, -self.x, -self.y)
    }
}

/// A screen-recorder camera (the Cursorful / Screen Studio feel): a critically damped spring chases a target that
/// jumps from shot to shot, so every move starts gently, never overshoots and settles in about `settle` seconds.
/// Zoom is sprung in log space, so zooming 1x -> 2x feels as even as 2x -> 4x. Integrated at 480 Hz from t = 0,
/// so the result is the same whichever frame a worker renders first.
pub fn spring_camera(t: f32, settle: f32, target: impl Fn(f32) -> View) -> View {
    let omega = 4.74 / settle.max(0.05); // critically damped: 95% of the way in `settle`
    let dt = 1. / 480.;
    let start = target(0.);
    let (mut x, mut y, mut z) = (start.x, start.y, start.zoom.ln());
    let (mut vx, mut vy, mut vz) = (0f32, 0f32, 0f32);
    let steps = (t.max(0.) / dt).round() as usize;
    for i in 0..steps {
        let g = target(i as f32 * dt);
        let (gz, w2, d) = (g.zoom.ln(), omega * omega, 2. * omega);
        vx += (w2 * (g.x - x) - d * vx) * dt;
        vy += (w2 * (g.y - y) - d * vy) * dt;
        vz += (w2 * (gz - z) - d * vz) * dt;
        x += vx * dt;
        y += vy * dt;
        z += vz * dt;
    }
    View { x, y, zoom: z.exp() }
}

/// A point moving through `keys` (time, x, y), easing in and out between each pair with a slight arc, like a hand
/// on a trackpad. Before the first key it rests on it; after the last, likewise.
pub fn glide(keys: &[(f32, f32, f32)], t: f32) -> (f32, f32) {
    if t <= keys[0].0 {
        return (keys[0].1, keys[0].2);
    }
    for w in keys.windows(2) {
        let ((t0, x0, y0), (t1, x1, y1)) = (w[0], w[1]);
        if t <= t1 {
            let k = inout3(ramp(t, t0, t1));
            let (dx, dy) = (x1 - x0, y1 - y0);
            let len = (dx * dx + dy * dy).sqrt().max(1.);
            // Bow the path a little to its left: straight lines read as robotic.
            let bow = (k * (1. - k)) * 4. * (len * 0.06).min(40.);
            return (lerp(x0, x1, k) - dy / len * bow, lerp(y0, y1, k) + dx / len * bow);
        }
    }
    let last = keys[keys.len() - 1];
    (last.1, last.2)
}

// ---------- drawing ----------

#[derive(Clone, Copy)]
pub struct Type {
    pub family: &'static str,
    pub weight: u16,
    pub size: f32,
    pub tracking: f32,
    pub fill: &'static str,
}

impl Type {
    pub const fn new(family: &'static str, weight: u16, size: f32, fill: &'static str) -> Self {
        Type { family, weight, size, tracking: 0., fill }
    }
    pub const fn track(mut self, tracking: f32) -> Self {
        self.tracking = tracking;
        self
    }
}

pub fn text(x: f32, y: f32, ty: Type, anchor: &'static str, opacity: f32, content: impl Into<String>) -> Svgr<'static> {
    let content: String = content.into();
    fframes::svgr!(<text x={x} y={y} font-family={ty.family} font-weight={ty.weight} font-size={ty.size}
        letter-spacing={ty.tracking} fill={ty.fill} text-anchor={anchor} opacity={opacity}>{content}</text>)
}

/// A soft drop shadow under a rounded box: stacked, widening, faint copies (cheaper than a blur filter, and
/// identical on every renderer).
pub fn shadow(x: f32, y: f32, w: f32, h: f32, r: f32, strength: f32, opacity: f32) -> Svgr<'static> {
    let layers = (0..8)
        .map(|i| {
            let s = (i + 1) as f32 * 1.6 * strength;
            let a = 0.022 * opacity * (8 - i) as f32 / 8.;
            fframes::svgr!(<rect x={x - s} y={y - s + s * 0.55} width={w + 2. * s} height={h + 2. * s} rx={r + s} fill="#202124" opacity={a}/>)
        })
        .collect::<Vec<_>>();
    fframes::svgr!(<g>{layers}</g>)
}

/// A rounded rectangle as a path starting at the middle of its left edge, drawn clockwise: the order the reference's
/// outlines trace in. Returns the path and its length.
pub fn round_rect(x: f32, y: f32, w: f32, h: f32, r: f32) -> (String, f32) {
    let my = y + h / 2.;
    let d = format!(
        "M{x} {my} V{} Q{x} {y} {} {y} H{} Q{} {y} {} {} V{} Q{} {} {} {} H{} Q{x} {} {x} {} Z",
        y + r,
        x + r,
        x + w - r,
        x + w,
        x + w,
        y + r,
        y + h - r,
        x + w,
        y + h,
        x + w - r,
        y + h,
        x + r,
        y + h,
        y + h - r
    );
    // Straight runs plus four quadratic corners (each ~1.1478 r long).
    let len = 2. * (w - 2. * r) + 2. * (h - 2. * r) + 4. * 1.1478 * r;
    (d, len)
}

/// `stroke-dasharray` / `stroke-dashoffset` that reveal `p` (0..1) of a stroke of length `len`.
/// One dash of the drawn length, then a gap longer than the whole path, offset 0: nothing shows before the trace
/// starts (an offset-shifted "l l" pattern left a stub at the path's start on Skia).
pub fn dash(len: f32, p: f32) -> (String, String) {
    let l = len * 1.01 + 2.;
    let drawn = (l * clamp01(p)).max(0.001);
    (format!("{drawn:.3} {:.1}", l * 2.), "0".to_string())
}

/// The four Google colours as a flat bar: `w` wide, `h` tall, at (x, y), colours in `order`.
pub fn colour_bar(x: f32, y: f32, w: f32, h: f32, order: [&'static str; 4]) -> Svgr<'static> {
    let q = w / 4.;
    let bars = order
        .iter()
        .enumerate()
        .map(|(i, c)| fframes::svgr!(<rect x={x + q * i as f32} y={y} width={q + 0.5} height={h} fill={*c}/>))
        .collect::<Vec<_>>();
    fframes::svgr!(<g>{bars}</g>)
}

/// A four-point sparkle (the agent mark in the flowchart), centred on (cx, cy).
pub fn sparkle(cx: f32, cy: f32, r: f32, fill: &'static str) -> Svgr<'static> {
    let k = r * 0.22;
    let d = format!(
        "M{cx} {} Q{} {} {} {cy} Q{} {} {cx} {} Q{} {} {} {cy} Q{} {} {cx} {} Z",
        cy - r,
        cx + k,
        cy - k,
        cx + r,
        cx + k,
        cy + k,
        cy + r,
        cx - k,
        cy + k,
        cx - r,
        cx - k,
        cy - k,
        cy - r
    );
    fframes::svgr!(<path d={d} fill={fill}/>)
}

/// The macOS-style pointer, tip at (x, y), drawn at `scale`; `press` 0..1 squeezes it on a click.
pub fn cursor(x: f32, y: f32, scale: f32, press: f32, opacity: f32) -> Svgr<'static> {
    let s = scale * (1. - 0.14 * press);
    fframes::svgr!(<g transform={format!("translate({x:.2} {y:.2}) scale({s:.4})")} opacity={opacity}>
        <path d="M1.5,2.5 L1.5,30 L8.6,23.4 L13.4,34.6 L18.6,32.4 L13.9,21.4 L23.6,21.4 Z" fill="#000000" opacity="0.28" transform="translate(1.2 2.2)"/>
        <path d="M0,0 L0,28 L7.1,21.4 L11.9,32.6 L17.1,30.4 L12.4,19.4 L22.1,19.4 Z" fill="#111111" stroke="#FFFFFF" stroke-width="2.2" stroke-linejoin="round"/>
    </g>)
}

/// A click ripple at (x, y), `since` seconds after the click; empty once it has faded.
pub fn ripple(x: f32, y: f32, since: f32, scale: f32) -> Svgr<'static> {
    if !(0. ..0.55).contains(&since) {
        return Svgr::empty();
    }
    let k = out3(since / 0.55);
    fframes::svgr!(<g>
        <circle cx={x} cy={y} r={(8. + 30. * k) * scale} fill={BLUE} opacity={0.22 * (1. - k)}/>
        <circle cx={x} cy={y} r={(8. + 30. * k) * scale} fill="none" stroke={BLUE} stroke-width={(3.5 * (1. - k) + 0.8) * scale} opacity={0.9 * (1. - k)}/>
    </g>)
}
