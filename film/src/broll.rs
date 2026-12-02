//! The b-roll scene: full-frame stock or generated footage with no presenter, the faceless explainer's hook. The clips
//! are cut to the film's clock by tools/broll_plate.sh, each one cutting in on a spoken word (script.toml), so this
//! scene only shows the plate's frame and, over some clips, a caption that builds in place like the slides do.
use crate::Plate;
use crate::cues::BROLL_CAPTIONS;
use crate::kit::*;
use fframes::Svgr;

/// Caption type: the stage's sans, bold, white, sized to read on a phone.
pub const CAPTION: Type = Type::new(SANS, 700, 76., "#FFFFFF");
/// Baseline of the caption, and the height of the shade that keeps it readable over any footage.
pub const CAPTION_Y: f32 = 960.;
pub const SHADE_H: f32 = 420.;
/// Longest caption that fits the frame at this size on one line.
pub const CAPTION_MAX_CHARS: usize = 40;

/// The caption showing at film second `s`, and how far into it we are.
pub fn caption_at(s: f32) -> Option<(f32, f32, &'static str)> {
    BROLL_CAPTIONS.iter().find(|c| s >= c.0 && s < c.1).map(|&(a, b, t)| (s - a, b - a, t))
}

/// Opacity of a caption `t` seconds into a `len`-second showing: fades in like a slide build (0.2 s, no movement)
/// a beat after its clip cuts in, and out just before the next cut.
pub fn caption_opacity(t: f32, len: f32) -> f32 {
    fade(t, 0.12, 0.2) * (1. - ramp(t, len - 0.18, len))
}

pub fn broll(s: f32, frame: Option<Plate>) -> Svgr<'static> {
    let picture = match frame {
        Some(h) => fframes::svgr!(<image href={h} x="0" y="0" width="1920" height="1080"/>),
        // No plate frame (a decode error): near-black, as the clip edges are, rather than a white hole.
        None => fframes::svgr!(<rect x="0" y="0" width="1920" height="1080" fill="#0B0B0C"/>),
    };
    let caption = match caption_at(s) {
        Some((t, len, words)) => {
            let o = caption_opacity(t, len);
            fframes::svgr!(<g opacity={o}>
                <defs>
                    <linearGradient id="brollshade" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="0" stop-color="#000000" stop-opacity="0"/>
                        <stop offset="1" stop-color="#000000" stop-opacity="0.72"/>
                    </linearGradient>
                </defs>
                <rect x="0" y={H - SHADE_H} width="1920" height={SHADE_H} fill="url(#brollshade)"/>
                {text(W / 2., CAPTION_Y, CAPTION.track(-0.6), "middle", 1., words)}
            </g>)
        }
        None => Svgr::empty(),
    };
    fframes::svgr!(<g>{picture}{caption}</g>)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::cues::TOTAL;

    #[test]
    fn captions_fit_and_sit_inside_the_film_in_order() {
        for w in BROLL_CAPTIONS.windows(2) {
            assert!(w[0].1 <= w[1].0, "captions overlap: {:?} and {:?}", w[0], w[1]);
        }
        for &(a, b, t) in BROLL_CAPTIONS.iter() {
            assert!(a >= 0. && b <= TOTAL + 1e-3 && b > a, "caption {t:?} at {a}..{b} is outside the film");
            assert!(t.chars().count() <= CAPTION_MAX_CHARS, "caption {t:?} is longer than {CAPTION_MAX_CHARS} characters");
        }
    }

    #[test]
    fn a_caption_builds_in_place_and_is_gone_by_the_next_cut() {
        assert_eq!(caption_opacity(0., 3.), 0.);
        assert!((caption_opacity(0.5, 3.) - 1.).abs() < 1e-4);
        assert!(caption_opacity(3., 3.) < 1e-4);
    }
}
