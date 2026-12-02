//! A talk-to-camera explainer in the Google stage look: one presenter, cut between three placements (full frame on
//! the blue cyc, a tall picture-in-picture beside the slide card, a small corner square) with hard cuts, while the
//! slides build inside themselves. Every frame is drawn with Skia at 60 fps.
//!
//! Three clocks agree:
//! * picture: `SCENES` (and `tools/segments.txt`, which `tools/plate.sh` cuts the speaker plate to);
//! * voice: `VOICE`, ElevenLabs lines placed in the scenes; builds inside scenes land on measured word times.
//!   All three are generated into `src/cues.rs` by `tools/voice.py`, so a new voice retimes the whole film;
//! * the speaker plate: plate frame N is film frame N, so every placement is a crop of the same picture.
//!
//! A film with no presenter scenes is faceless: b-roll (`broll`) and drawn scenes (`code`) over a voice and a music
//! bed, with no take and no plate.
pub mod broll;
pub mod code;
pub mod cues;
pub mod kit;
pub mod screen;
pub mod slides;

use fframes::{
    AudioMap, AudioTimestamp, AudioTrack, Color, Ducking, Duration, FFramesContext, FFramesSyncedVideoFrame, Frame, Scene, Scenes,
    Svgr, SyncVideoFrameInput, Video,
};
use kit::*;
use std::sync::Arc;

/// One frame of the speaker plate, ready for an <image href>.
pub type Plate = Arc<fframes::media::PreloadedImageData>;

fframes::include_media_dir!(pub struct FilmMedia, "media");

pub use cues::{KINDS, SCENES, TOTAL, VOICE};

/// Where the presenter is.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Place {
    Full,
    Tall,
    Corner,
    Off,
}

/// Where the presenter sits in a scene of this kind (script.toml's `kind`).
pub fn place_of(kind: &str) -> Place {
    match kind {
        "full" => Place::Full,
        "card" | "split" | "section" => Place::Tall,
        "focus" | "screen" => Place::Corner,
        _ => Place::Off,
    }
}

// The tall PiP: the 3 px frame at (1420, 162) 450 x 756, r36; the picture inside it, and where the plate sits so the
// crop shows head and chest (the reference crops the same take, 1.15x).
pub const TALL: (f32, f32, f32, f32, f32) = (1423., 165., 444., 750., 33.);
pub const TALL_PLATE: (f32, f32, f32, f32) = (541., 79., 2208., 1242.);
// The corner square: 257 x 258 at (1560, 762), r10; head and shoulders.
pub const CORNER: (f32, f32, f32, f32, f32) = (1560., 762., 257., 258., 10.);
pub const CORNER_PLATE: (f32, f32, f32, f32) = (1093., 724., 1190., 670.);

pub fn frames(s: f32) -> usize {
    (s * FPS).round() as usize
}

#[derive(Debug)]
pub struct Shot {
    name: &'static str,
    length: usize,
}

impl Scene for Shot {
    fn name(&self) -> &'static str {
        self.name
    }
    fn duration(&self) -> Duration<'_> {
        Duration::Frames(self.length)
    }
    fn render_frame<'a>(&'a self, _frame: Frame, _ctx: &FFramesContext<'a, '_>) -> Svgr<'a> {
        // Drawn by Film::render_frame, which owns the speaker plate.
        Svgr::empty()
    }
}

#[derive(Debug)]
pub struct Film {
    shots: Vec<Shot>,
}

impl Default for Film {
    fn default() -> Self {
        Self::new()
    }
}

impl Film {
    pub fn new() -> Self {
        let shots = SCENES.iter().map(|&(name, a, b)| Shot { name, length: frames(b) - frames(a) }).collect();
        Film { shots }
    }

    fn scene_at(g: usize) -> usize {
        SCENES.iter().position(|s| g < frames(s.2)).unwrap_or(SCENES.len() - 1)
    }

    /// The presenter in their placement for this scene. `plate` is this frame of the speaker plate.
    fn speaker(place: Place, plate: Option<Plate>) -> Svgr<'static> {
        let Some(h) = plate else {
            // No plate (a decode error): the backdrop blue keeps the frame honest rather than black.
            return match place {
                Place::Full => fframes::svgr!(<rect x="0" y="0" width="1920" height="1080" fill="#70A9EC"/>),
                _ => Svgr::empty(),
            };
        };
        match place {
            Place::Full => fframes::svgr!(<image href={h} x="0" y="0" width="1920" height="1080"/>),
            Place::Tall => {
                let (x, y, w, hh, r) = TALL;
                let (px, py, pw, ph) = TALL_PLATE;
                fframes::svgr!(<g>
                    <defs><clipPath id="tallcam"><rect x={x} y={y} width={w} height={hh} rx={r}/></clipPath></defs>
                    <g clip-path="url(#tallcam)"><image href={h} x={px} y={py} width={pw} height={ph}/></g>
                    <rect x={x - 1.5} y={y - 1.5} width={w + 3.} height={hh + 3.} rx={r + 1.5} fill="none" stroke={FRAME} stroke-width="3"/>
                </g>)
            }
            Place::Corner => {
                let (x, y, w, hh, r) = CORNER;
                let (px, py, pw, ph) = CORNER_PLATE;
                fframes::svgr!(<g>
                    {shadow(x, y, w, hh, r, 1.2, 1.)}
                    <defs><clipPath id="cornercam"><rect x={x} y={y} width={w} height={hh} rx={r}/></clipPath></defs>
                    <g clip-path="url(#cornercam)"><image href={h} x={px} y={py} width={pw} height={ph}/></g>
                </g>)
            }
            Place::Off => Svgr::empty(),
        }
    }

    /// Film frame `g`. `plate` is this frame of the speaker plate; `rec` is this frame of the screen plate in a screen
    /// scene, or of the b-roll plate in a broll scene.
    pub fn draw(&self, g: usize, plate: Option<Plate>, rec: Option<Plate>) -> Svgr<'static> {
        let i = Self::scene_at(g);
        let (_, a, _) = SCENES[i];
        let t = (g - frames(a)) as f32 / FPS;
        let kind = KINDS[i];
        let place = place_of(kind);
        let slide = match kind {
            "card" => slides::card(i, t),
            "split" => slides::split(t),
            "section" => slides::section(t),
            "code" => code::code(t),
            "focus" => slides::focus(t),
            "screen" => screen::screen(i, t, rec),
            "broll" => broll::broll(g as f32 / FPS, rec),
            _ => Svgr::empty(),
        };
        let speaker = Self::speaker(place, plate);
        fframes::svgr!(<g>
            {slide}
            {speaker}
            {lower_third()}
        </g>)
    }
}

/// The name card: always on, never animated (the reference holds it for the whole talk). script.toml's [presenter]
/// names it; without one there is no card.
pub fn lower_third() -> Svgr<'static> {
    let Some((name, role)) = cues::LOWER_THIRD else {
        return Svgr::empty();
    };
    let (x, y, w, h) = (48., 905., 484., 137.);
    // The mark tile: 84 px, a three-colour arc (a neutral placeholder for your own mark).
    let (mx, my) = (x + 24., y + (h - 6.) / 2. - 42.);
    fframes::svgr!(<g>
        {shadow(x, y, w, h, 6., 1.1, 1.)}
        <defs><clipPath id="ltcard"><rect x={x} y={y} width={w} height={h} rx="6"/></clipPath></defs>
        <g clip-path="url(#ltcard)">
            <rect x={x} y={y} width={w} height={h} fill="#FFFFFF"/>
            {colour_bar(x, y + h - 6., w, 6., [BLUE, RED, YELLOW, GREEN])}
        </g>
        <rect x={mx} y={my} width="84" height="84" rx="16" fill="#F1F3F4"/>
        <g transform={format!("translate({} {})", mx + 14., my + 14.)}>
            <path d="M8 46 C 14 18, 42 18, 48 46" fill="none" stroke={BLUE} stroke-width="7" stroke-linecap="round"/>
            <path d="M16 46 C 20 30, 36 30, 40 46" fill="none" stroke={RED} stroke-width="6" stroke-linecap="round"/>
            <circle cx="28" cy="44" r="5" fill={YELLOW}/>
        </g>
        {text(mx + 84. + 24., y + 70., Type::new(SANS, 500, 46., INK).track(-0.3), "start", 1., name)}
        {text(mx + 84. + 24., y + 106., Type::new(SANS, 400, 28., GREY), "start", 1., role)}
    </g>)
}

impl Video for Film {
    const FPS: usize = 60;
    const WIDTH: usize = 1920;
    const HEIGHT: usize = 1080;
    const BACKGROUND_COLOR: Color = Color::WHITE;

    fn duration(&self) -> Duration<'_> {
        Duration::Frames(frames(TOTAL))
    }

    fn define_scenes(&self) -> Scenes<'_> {
        Scenes::from(self.shots.iter().map(|s| s as &dyn Scene).collect::<Vec<_>>())
    }

    fn audio(&self) -> AudioMap<'_> {
        use AudioTimestamp::Second;
        let tracks = VOICE
            .iter()
            .map(|&(file, at)| AudioTrack::new(file, Second(at)..AudioTimestamp::Eof).voice().gain_db(0.5))
            .chain(cues::MUSIC.iter().map(|&(file, a, b, gain, duck, fade)| {
                // A bed under the voice: matched to the voice's loudness by tools/voice.py, set `gain` under it, and
                // eased down a little more while a line is spoken. Phrases close together merge so it never pumps.
                AudioTrack::new(file, Second(a)..Second(b))
                    .gain_db(gain)
                    .fade_in(fade)
                    .fade_out(fade)
                    .duck(Ducking { depth_db: duck, attack: 0.25, hold: 0.4, release: 1.0, merge_gap: 1.2 })
            }))
            .collect::<Vec<_>>();
        AudioMap::from(tracks)
    }

    fn render_frame<'a>(&'a self, frame: Frame, ctx: &FFramesContext<'a, '_>) -> Svgr<'a> {
        let g = frame.global_index;
        let kind = KINDS[Self::scene_at(g)];
        let place = place_of(kind);
        // The screen and b-roll plates are only decoded inside their own scenes; a film with none never opens them.
        let rec = match kind {
            "screen" | "broll" => frame
                .get_synced_video_frame(ctx, if kind == "screen" { "screen.mp4" } else { "broll.mp4" }, &SyncVideoFrameInput::default())
                .map(|f| f.into_image().href()),
            _ => None,
        };
        let plate = if place == Place::Off {
            None
        } else {
            frame
                .get_synced_video_frame(ctx, "plate.mp4", &SyncVideoFrameInput::default())
                .map(|f| f.into_image().href())
        };
        fframes::svgr!(<svg xmlns="http://www.w3.org/2000/svg" width="1920" height="1080" viewBox="0 0 1920 1080">
            {self.draw(g, plate, rec)}
        </svg>)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn scenes_are_contiguous_and_end_on_the_total() {
        assert_eq!(SCENES[0].1, 0.);
        assert!(SCENES.windows(2).all(|w| w[0].2 == w[1].1));
        assert_eq!(SCENES[SCENES.len() - 1].2, TOTAL);
    }

    #[test]
    fn every_scene_is_a_whole_number_of_frames_and_they_sum_to_the_film() {
        let sum: usize = SCENES.iter().map(|s| frames(s.2) - frames(s.1)).sum();
        assert_eq!(sum, frames(TOTAL));
    }

    #[test]
    fn the_plate_segments_match_the_scenes() {
        let segs: Vec<(f32, f32, f32)> = include_str!("../tools/segments.txt")
            .lines()
            .filter(|l| !l.starts_with('#') && !l.trim().is_empty())
            .map(|l| {
                let v: Vec<f32> = l.split_whitespace().take(3).map(|x| x.parse().unwrap()).collect();
                (v[0], v[1], v[2])
            })
            .collect();
        assert_eq!(segs.len(), SCENES.len());
        for (((_, a, b), (sa, sb, src)), kind) in SCENES.iter().zip(&segs).zip(KINDS) {
            assert!((a - sa).abs() < 1e-4 && (b - sb).abs() < 1e-4, "segment {sa}..{sb} != scene {a}..{b}");
            if *src < 0.0 {
                // A blank stretch of the plate (-1): only for a scene that does not draw the presenter.
                assert!(["code", "broll"].contains(&kind), "segment {sa}..{sb} is blank under a {kind} scene");
                continue;
            }
            assert!(src + (b - a) <= cues::TAKE, "segment {sa}..{sb} runs past the end of the take");
        }
    }

    #[test]
    fn every_scene_has_a_known_kind_and_screen_scenes_have_a_recording() {
        assert_eq!(KINDS.len(), SCENES.len());
        let recs: Vec<(f32, f32, String)> = include_str!("../tools/screens.txt")
            .lines()
            .filter(|l| !l.starts_with('#') && !l.trim().is_empty())
            .map(|l| {
                let v: Vec<&str> = l.split_whitespace().collect();
                (v[0].parse().unwrap(), v[1].parse().unwrap(), v[3].to_string())
            })
            .collect();
        assert_eq!(recs.len(), SCENES.len(), "tools/screens.txt is stale: run tools/voice.py --cues-only");
        for (i, ((_, a, b), kind)) in SCENES.iter().zip(KINDS).enumerate() {
            assert!(["full", "card", "split", "section", "code", "focus", "screen", "broll"].contains(&kind), "scene {i}: kind {kind}");
            let (ra, rb, rec) = &recs[i];
            assert!((a - ra).abs() < 1e-4 && (b - rb).abs() < 1e-4, "screens.txt row {i} != scene {a}..{b}");
            assert_eq!(kind == "screen", rec != "-", "scene {i} ({kind}) and its recording {rec} disagree");
        }
    }

    #[test]
    fn the_broll_cut_list_covers_the_film_frame_for_frame_and_only_broll_scenes_have_clips() {
        let rows: Vec<(f32, f32, String, String)> = include_str!("../tools/brolls.txt")
            .lines()
            .filter(|l| !l.starts_with('#') && !l.trim().is_empty())
            .map(|l| {
                let v: Vec<&str> = l.split_whitespace().collect();
                (v[0].parse().unwrap(), v[1].parse().unwrap(), v[3].to_string(), v[4].to_string())
            })
            .collect();
        assert_eq!(rows[0].0, 0., "tools/brolls.txt is stale: run tools/voice.py --cues-only");
        assert!(rows.windows(2).all(|w| (w[0].1 - w[1].0).abs() < 1e-4), "b-roll rows leave a gap or overlap");
        assert!((rows[rows.len() - 1].1 - TOTAL).abs() < 1e-4, "b-roll rows end at {}, not {TOTAL}", rows[rows.len() - 1].1);
        let n: usize = rows.iter().map(|r| frames(r.1) - frames(r.0)).sum();
        assert_eq!(n, frames(TOTAL));
        for (a, b, clip, scene) in &rows {
            let i = SCENES.iter().position(|s| s.0 == scene).unwrap_or_else(|| panic!("row {a}..{b}: no scene {scene}"));
            let (_, sa, sb) = SCENES[i];
            assert!(*a >= sa - 1e-4 && *b <= sb + 1e-4, "row {a}..{b} of {scene} runs outside it ({sa}..{sb})");
            assert_eq!(KINDS[i] == "broll", clip != "-", "scene {scene} ({}) and its clip {clip} disagree", KINDS[i]);
            assert!(frames(*b) > frames(*a), "row {a}..{b} of {scene} is shorter than a frame");
        }
    }

    #[test]
    fn music_beds_play_in_order_inside_the_film_and_sit_under_the_voice() {
        for w in cues::MUSIC.windows(2) {
            assert!((w[0].2 - w[1].1).abs() < 1e-3, "music {} ends at {}, {} starts at {}", w[0].0, w[0].2, w[1].0, w[1].1);
        }
        for &(f, a, b, gain, duck, fade) in cues::MUSIC.iter() {
            assert!(a >= 0. && b <= TOTAL + 1e-3 && b > a, "music {f} at {a}..{b} is outside the film");
            assert!(gain < 0. && duck <= 0., "music {f} must sit under the voice: gain {gain}, duck {duck}");
            assert!(fade * 2. <= b - a, "music {f}: its fades are longer than its stretch");
        }
    }

    #[test]
    fn every_card_scene_has_its_card_and_its_points_land_inside_it() {
        for (i, ((_, a, b), kind)) in SCENES.iter().zip(KINDS).enumerate() {
            let card = cues::CARDS.iter().find(|c| c.0 == i);
            assert_eq!(kind == "card", card.is_some(), "scene {i} ({kind}) and CARDS disagree");
            if let Some(&(_, heading, points)) = card {
                assert!(!heading.is_empty() && points.len() <= 5, "scene {i}: heading {heading:?}, {} points", points.len());
                for &(p, at) in points {
                    assert!(at >= 0. && at + 0.4 <= b - a, "scene {i}: point {p:?} lands at {at} s, past its {} s scene", b - a);
                }
            }
        }
    }

    #[test]
    fn every_voice_line_ends_inside_its_scene() {
        for (i, ((_, at), spoken)) in VOICE.iter().zip(cues::VOICE_SPOKEN).enumerate() {
            let (_, a, b) = SCENES[i];
            assert!(*at >= a && at + spoken <= b + 1e-3, "vo{:02} ({at}..{}) is not inside {a}..{b}", i + 1, at + spoken);
        }
    }

    #[test]
    fn voice_lines_start_inside_the_film_in_order() {
        assert!(VOICE.windows(2).all(|w| w[0].1 < w[1].1));
        assert!(VOICE.iter().all(|v| v.1 < TOTAL));
    }

    #[test]
    fn the_camera_settles_on_its_target() {
        let target = |t: f32| if t < 1. { View::new(960., 540., 1.) } else { View::new(700., 400., 2.) };
        let v = spring_camera(3., 0.8, target);
        assert!((v.x - 700.).abs() < 1. && (v.y - 400.).abs() < 1. && (v.zoom - 2.).abs() < 0.01, "{v:?}");
        // Starts gently: a frame after the target jumps, the camera has barely moved.
        let early = spring_camera(1. + 1. / 60., 0.8, target);
        assert!((early.x - 960.).abs() < 6., "{early:?}");
    }

    #[test]
    fn the_camera_never_overshoots() {
        let target = |t: f32| if t < 0.5 { View::new(0., 0., 1.) } else { View::new(100., 0., 1.) };
        for k in 0..240 {
            let v = spring_camera(0.5 + k as f32 / 60., 0.7, target);
            assert!(v.x <= 100.001, "overshot at frame {k}: {}", v.x);
        }
    }
}
