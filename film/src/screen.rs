//! The screen scene: a recording (tools/record.sh, cut to the film's clock by tools/screen_plate.sh) playing inside a
//! window on the cyc, with the presenter in the corner square. The camera works like a screen-recorder editor: it
//! rests on the whole window, and on each zoom key (a spoken cue word, from script.toml) a critically damped spring
//! carries it in on the part of the recording being talked about, then back out.
use crate::cues::{SCREEN_TITLES, SCREEN_ZOOMS};
use crate::kit::*;
use crate::Plate;
use fframes::Svgr;

/// The window: the same footprint and chrome as the code scene's editor, 16:9 inside the title bar.
pub const WX: f32 = 160.;
pub const WY: f32 = 68.;
pub const WW: f32 = 1600.;
pub const BAR: f32 = 44.;
/// The recording's box inside the window (16:9). tools/screen_plate.sh fits every recording to 16:9 at its own
/// resolution, and it is drawn into this box.
pub const CW: f32 = 1600.;
pub const CH: f32 = 900.;
pub const WH: f32 = BAR + CH;
/// How long a camera move takes to settle (seconds).
pub const SETTLE: f32 = 0.8;

/// A point of the recording (fractions of its width and height) in stage pixels.
pub fn on_stage(x: f32, y: f32) -> (f32, f32) {
    (WX + x.clamp(0., 1.) * CW, WY + BAR + y.clamp(0., 1.) * CH)
}

/// Keep the view on the backdrop: never show past the edge of the 1920 x 1080 stage.
fn clamp_view(v: View) -> View {
    let zoom = v.zoom.max(1.);
    let (hw, hh) = (W / 2. / zoom, H / 2. / zoom);
    View { x: v.x.clamp(hw, W - hw), y: v.y.clamp(hh, H - hh), zoom }
}

/// Where the camera is headed at `t` seconds into scene `scene`: the latest zoom key at or before `t`.
pub fn target(scene: usize, t: f32) -> View {
    let mut v = View::new(W / 2., H / 2., 1.);
    for &(s, at, x, y, zoom) in SCREEN_ZOOMS.iter() {
        if s == scene && at <= t {
            v = if zoom <= 1.001 {
                View::new(W / 2., H / 2., 1.)
            } else {
                let (sx, sy) = on_stage(x, y);
                View::new(sx, sy, zoom)
            };
        }
    }
    clamp_view(v)
}

pub fn camera(scene: usize, t: f32) -> View {
    spring_camera(t, SETTLE, |u| target(scene, u))
}

fn wallpaper() -> Svgr<'static> {
    fframes::svgr!(<g>
        <defs>
            <radialGradient id="scrd" gradientUnits="userSpaceOnUse" cx="0" cy="0" r="1" gradientTransform="translate(153.6 64.8) scale(1100 800)">
                <stop offset="0" stop-color="#5E9BE4" stop-opacity="1"/><stop offset="0.7" stop-color="#5E9BE4" stop-opacity="0"/>
            </radialGradient>
            <radialGradient id="scrl" gradientUnits="userSpaceOnUse" cx="0" cy="0" r="1" gradientTransform="translate(1497.6 950.4) scale(1400 900)">
                <stop offset="0" stop-color="#8CC6FC" stop-opacity="1"/><stop offset="0.7" stop-color="#8CC6FC" stop-opacity="0"/>
            </radialGradient>
        </defs>
        <rect x="-200" y="-200" width="2320" height="1480" fill="#70A9EC"/>
        <rect x="-200" y="-200" width="2320" height="1480" fill="url(#scrd)"/>
        <rect x="-200" y="-200" width="2320" height="1480" fill="url(#scrl)"/>
    </g>)
}

/// Traffic lights and an address pill holding the scene's title.
fn title_bar(title: &'static str) -> Svgr<'static> {
    let pill_w = (title.chars().count() as f32 * 9.2 + 64.).clamp(260., 760.);
    let px = WX + (WW - pill_w) / 2.;
    let lock_x = px + 22.;
    fframes::svgr!(<g>
        <rect x={WX} y={WY} width={WW} height={BAR} fill="#2B2B2D"/>
        <circle cx={WX + 26.} cy={WY + 22.} r="6.5" fill="#FF5F57"/>
        <circle cx={WX + 48.} cy={WY + 22.} r="6.5" fill="#FEBC2E"/>
        <circle cx={WX + 70.} cy={WY + 22.} r="6.5" fill="#28C840"/>
        <rect x={px} y={WY + 8.} width={pill_w} height="28" rx="8" fill="#1E1E20"/>
        <rect x={lock_x - 5.} y={WY + 21.} width="10" height="8" rx="1.5" fill="#9D9D9D"/>
        <path d={format!("M{} {} v-3 a3.2 3.2 0 0 1 6.4 0 v3", lock_x - 3.2, WY + 21.)} fill="none" stroke="#9D9D9D" stroke-width="1.6"/>
        {text(px + pill_w / 2. + 8., WY + 27., Type::new(SANS, 400, 16., "#BDBDBD"), "middle", 1., title)}
    </g>)
}

/// Scene `scene`, `t` seconds in; `rec` is this film frame of the screen plate.
pub fn screen(scene: usize, t: f32, rec: Option<Plate>) -> Svgr<'static> {
    let cam = camera(scene, t);
    let (cx, cy) = (WX, WY + BAR);
    let content = match rec {
        Some(h) => fframes::svgr!(<image href={h} x={cx} y={cy} width={CW} height={CH}/>),
        // A decode error: an empty dark page rather than a black hole.
        None => fframes::svgr!(<rect x={cx} y={cy} width={CW} height={CH} fill="#131314"/>),
    };
    fframes::svgr!(<g>
        <g transform={cam.transform()}>
            {wallpaper()}
            {shadow(WX, WY, WW, WH, 14., 3.2, 1.6)}
            <defs><clipPath id="screenwin"><rect x={WX} y={WY} width={WW} height={WH} rx="14"/></clipPath></defs>
            <g clip-path="url(#screenwin)">
                <rect x={cx} y={cy} width={CW} height={CH} fill="#FFFFFF"/>
                {content}
                {title_bar(SCREEN_TITLES[scene])}
            </g>
            <rect x={WX + 0.5} y={WY + 0.5} width={WW - 1.} height={WH - 1.} rx="13.5" fill="none" stroke="#FFFFFF" stroke-opacity="0.14"/>
        </g>
    </g>)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::cues::{KINDS, SCENES};

    #[test]
    fn zoom_keys_belong_to_screen_scenes_and_run_forward_inside_them() {
        for w in SCREEN_ZOOMS.windows(2) {
            assert!(w[0].0 < w[1].0 || w[0].1 <= w[1].1, "zoom keys out of order: {w:?}");
        }
        for &(s, at, x, y, zoom) in SCREEN_ZOOMS.iter() {
            assert_eq!(KINDS[s], "screen", "zoom key on scene {s}, which is not a screen scene");
            let (_, a, b) = SCENES[s];
            assert!(at >= 0. && at < b - a, "zoom key at {at} s is outside scene {s} ({} s long)", b - a);
            assert!((0. ..=1.).contains(&x) && (0. ..=1.).contains(&y) && (1. ..=4.).contains(&zoom), "zoom key {x} {y} {zoom}");
        }
    }

    #[test]
    fn the_screen_camera_stays_on_the_stage_and_never_jumps() {
        for (s, (_, a, b)) in SCENES.iter().enumerate().filter(|(s, _)| KINDS[*s] == "screen") {
            let mut last = camera(s, 0.);
            for f in 1..((b - a) * FPS) as usize {
                let v = camera(s, f as f32 / FPS);
                let (hw, hh) = (W / 2. / v.zoom, H / 2. / v.zoom);
                assert!(v.x - hw >= -1. && v.x + hw <= W + 1. && v.y - hh >= -1. && v.y + hh <= H + 1., "scene {s} frame {f}: {v:?}");
                assert!((v.x - last.x).abs() < 40. && (v.y - last.y).abs() < 40. && (v.zoom / last.zoom - 1.).abs() < 0.05, "scene {s} frame {f}");
                last = v;
            }
        }
    }

    #[test]
    fn a_point_of_the_recording_maps_inside_the_window() {
        assert_eq!(on_stage(0., 0.), (WX, WY + BAR));
        assert_eq!(on_stage(1., 1.), (WX + CW, WY + BAR + CH));
    }
}
