//! The slide scenes: a general card any script can fill (heading and points from script.toml), and this film's own
//! slides: the split card with its pattern cards, the section card, and the flowchart.
//! Builds are timed to the voice: word times from tools/words.json plus the line's offset in the scene.
use crate::cues::*;
use crate::kit::*;
use fframes::Svgr;

/// The slide card and the empty PiP frame beside it (the presenter is drawn into it by the film).
fn stage(card_body: Svgr<'static>) -> Svgr<'static> {
    fframes::svgr!(<g>
        <rect x="0" y="0" width="1920" height="1080" fill="#FFFFFF"/>
        <rect x="49.5" y="163.5" width="1341" height="753" rx="34.5" fill="#FFFFFF" stroke={FRAME} stroke-width="3"/>
        {card_body}
        <rect x="1421.5" y="163.5" width="447" height="753" rx="34.5" fill="#70A9EC" stroke={FRAME} stroke-width="3"/>
    </g>)
}

// ---------- card: any script's heading and points ----------

/// A size that fits `chars` characters of a font across `room` pixels, between `min` and `max`.
fn fit(chars: usize, room: f32, max: f32, min: f32) -> f32 {
    // Google Sans averages about 0.5 em per character in sentence case.
    (room / (chars.max(1) as f32 * 0.5)).clamp(min, max)
}

/// A card scene: the heading lands with the cut, a short colour rule draws under it, and each point rises in on
/// its cue word (or in a stagger after the heading), a coloured dot leading it.
pub fn card(scene: usize, t: f32) -> Svgr<'static> {
    let Some(&(_, heading, points)) = CARDS.iter().find(|c| c.0 == scene) else {
        return stage(Svgr::empty());
    };
    let room = 1140.;
    let hs = fit(heading.chars().count(), room, 72., 40.);
    let rule = out3(ramp(t, 0.05, 0.55));
    let dots = [BLUE, RED, YELLOW, GREEN, BLUE];
    let n = points.len().max(1) as f32;
    // Points share the card's lower part evenly; fewer points sit larger and further apart.
    let gap = (520. / n).clamp(84., 120.);
    let items = points
        .iter()
        .enumerate()
        .map(|(k, &(p, at))| {
            let a = out3(ramp(t, at, at + 0.4));
            let y = 450. + k as f32 * gap + (1. - a) * 18.;
            let size = fit(p.chars().count(), room - 60., 44., 26.);
            fframes::svgr!(<g opacity={a}>
                <circle cx="132" cy={y - size * 0.34} r="9" fill={dots[k % dots.len()]}/>
                {text(164., y, Type::new(SANS, 400, size, INK2), "start", 1., p)}
            </g>)
        })
        .collect::<Vec<_>>();
    stage(fframes::svgr!(<g>
        {text(117., 330., Type::new(SANS, 500, hs, INK).track(-0.5), "start", 1., heading)}
        <rect x="117" y="368" width={360. * rule} height="6" rx="3" fill={BLUE}/>
        {items}
    </g>))
}

// ---------- split: "Three ways to wire agents" ----------

/// vo02 starts 0.25 s into the scene; "Sequential" at 1.39, "Parallel" at 3.94, "Hierarchical" at 7.19,
/// "specialist" at 9.38 (words.json). Each card lands just before its word.
// Each pattern card fades in just ahead of its name; the four kinds follow "specialist" (cues from tools/voice.py).
const PAT_AT: [f32; 3] = [SPLIT_SEQUENTIAL + LEAD_SPLIT - 0.12, SPLIT_PARALLEL + LEAD_SPLIT - 0.12, SPLIT_HIERARCHICAL + LEAD_SPLIT - 0.12];
const KIND_AT: f32 = SPLIT_SPECIALIST + LEAD_SPLIT + 0.2;

fn card_shadow(x: f32, y: f32, w: f32, h: f32) -> Svgr<'static> {
    fframes::svgr!(<g>
        <rect x={x - 1.} y={y + 1.} width={w + 2.} height={h + 2.} fill="#3C4043" opacity="0.10"/>
        <rect x={x - 3.} y={y} width={w + 6.} height={h + 6.} rx="3" fill="#3C4043" opacity="0.05"/>
        <rect x={x - 5.} y={y} width={w + 10.} height={h + 10.} rx="6" fill="#3C4043" opacity="0.03"/>
    </g>)
}

fn pattern_card(i: usize, opacity: f32) -> Svgr<'static> {
    let x = 51. + [56., 491., 926.][i];
    let y = 305.;
    let (name, colour, cap1, cap2) = [
        ("Sequential", "#4285F4", "Chains specialised models", "in a pipeline."),
        ("Parallel", "#F4B400", "Several models at once,", "outputs merged."),
        ("Hierarchical", "#D93025", "A router sends each request", "to the right specialist."),
    ][i];
    let diagram = match i {
        0 => fframes::svgr!(<g>
            <line x1="22" y1="58" x2="278" y2="58" stroke="#4285F4" stroke-width="3"/>
            <circle cx="22" cy="58" r="10" fill="#4285F4"/><circle cx="112" cy="58" r="20" fill="#174EA6"/>
            <circle cx="196" cy="58" r="20" fill="#174EA6"/><circle cx="278" cy="58" r="10" fill="#4285F4"/>
            {text(112., 63., Type::new(SANS, 500, 12., "#FFFFFF"), "middle", 1., "LLM")}
            {text(196., 63., Type::new(SANS, 500, 12., "#FFFFFF"), "middle", 1., "LLM")}
            {text(10., 26., Type::new(SANS, 400, 15., "#3C4043"), "start", 1., "Input")}
            {text(290., 26., Type::new(SANS, 400, 15., "#3C4043"), "end", 1., "Output")}
        </g>),
        1 => fframes::svgr!(<g>
            <path d="M22 58 C60 58 70 22 100 22 M22 58 H100 M22 58 C60 58 70 94 100 94 M100 22 C140 22 150 58 190 58 M100 58 H190 M100 94 C140 94 150 58 190 58 H278" fill="none" stroke="#F4B400" stroke-width="3"/>
            <circle cx="22" cy="58" r="10" fill="#F4B400"/><circle cx="100" cy="22" r="13" fill="#E37400"/>
            <circle cx="100" cy="58" r="13" fill="#E37400"/><circle cx="100" cy="94" r="13" fill="#E37400"/>
            <circle cx="190" cy="58" r="17" fill="#F4B400"/><circle cx="278" cy="58" r="10" fill="#F4B400"/>
            {text(236., 40., Type::new(SANS, 400, 13., "#3C4043"), "middle", 1., "Aggregator")}
        </g>),
        _ => fframes::svgr!(<g>
            <path d="M22 58 H110 M110 58 C150 58 160 22 196 22 M110 58 H196 M110 58 C150 58 160 94 196 94 M196 22 C236 22 240 58 278 58 M196 58 H278" fill="none" stroke="#D93025" stroke-width="3"/>
            <path d="M196 94 C236 94 240 58 278 58" fill="none" stroke="#D93025" stroke-width="2" stroke-dasharray="5 5"/>
            <circle cx="22" cy="58" r="10" fill="#D93025"/><circle cx="110" cy="58" r="19" fill="#EA4335"/>
            <circle cx="196" cy="22" r="12" fill="#A50E0E"/><circle cx="196" cy="58" r="12" fill="#A50E0E"/>
            <circle cx="196" cy="94" r="12" fill="#A50E0E"/><circle cx="278" cy="58" r="10" fill="#D93025"/>
            {text(110., 63., Type::new(SANS, 500, 11., "#FFFFFF"), "middle", 1., "LLM")}
            {text(110., 25., Type::new(SANS, 400, 13., "#3C4043"), "middle", 1., "Router")}
        </g>),
    };
    let (w, h) = (362., 228.);
    fframes::svgr!(<g opacity={opacity}>
        {card_shadow(x, y, w, h)}
        <rect x={x} y={y} width={w} height={h} fill="#FFFFFF"/>
        <rect x={x} y={y} width={w} height="38" fill={colour}/>
        {text(x + w / 2., y + 27., Type::new(SANS, 400, 24., "#FFFFFF"), "middle", 1., name)}
        <rect x={x + 29.} y={y + 51.} width="304" height="102" fill="#FFFFFF" stroke={colour} stroke-width="2"/>
        <g transform={format!("translate({} {})", x + 31., y + 52.)}>{diagram}</g>
        {text(x + w / 2., y + 184., Type::new(SANS, 400, 17., "#3C4043"), "middle", 1., cap1)}
        {text(x + w / 2., y + 207., Type::new(SANS, 400, 17., "#3C4043"), "middle", 1., cap2)}
    </g>)
}

fn pill(x: f32, y: f32, colour: &'static str) -> Svgr<'static> {
    fframes::svgr!(<g>
        <rect x={x} y={y} width="62" height="40" rx="20" fill="none" stroke={colour} stroke-width="4"/>
        <circle cx={x + 22.} cy={y + 20.} r="4" fill={colour}/><circle cx={x + 40.} cy={y + 20.} r="4" fill={colour}/>
    </g>)
}

fn kind_card(i: usize, opacity: f32) -> Svgr<'static> {
    let x = 51. + [56., 376., 696., 1016.][i];
    let y = 553.;
    let name = ["Sequential agent", "Parallel agent", "Loop agent", "LLM agent"][i];
    let art = match i {
        0 => fframes::svgr!(<g>
            <path d="M76 112 H100 M168 112 H192" stroke="#9AA0A6" stroke-width="2"/>
            {pill(12., 92., "#4285F4")}{pill(104., 92., "#4285F4")}{pill(196., 92., "#4285F4")}
        </g>),
        1 => fframes::svgr!(<g>
            <path d="M60 52 H120 M60 112 H120 M60 172 H120" stroke="#9AA0A6" stroke-width="2"/>
            {pill(132., 32., "#F4B400")}{pill(132., 92., "#F4B400")}{pill(132., 152., "#F4B400")}
        </g>),
        2 => fframes::svgr!(<g>
            <path d="M12 72 H54 M122 72 H156 M191 94 V138 M156 162 H124 M89 138 V96" stroke="#9AA0A6" stroke-width="2" fill="none"/>
            {pill(58., 52., "#D93025")}{pill(160., 52., "#D93025")}{pill(58., 142., "#D93025")}{pill(160., 142., "#D93025")}
        </g>),
        _ => fframes::svgr!(<g>
            <path d="M135 40 L45 130 M135 40 V130 M135 40 L225 130" stroke="#9AA0A6" stroke-width="2"/>
            {pill(14., 132., "#D93025")}{pill(104., 132., "#D93025")}{pill(194., 132., "#D93025")}
        </g>),
    };
    let (w, h) = (270., 290.);
    fframes::svgr!(<g opacity={opacity}>
        {card_shadow(x, y, w, h)}
        <rect x={x} y={y} width={w} height={h} fill="#FFFFFF"/>
        {text(x + w / 2., y + 43., Type::new(SANS, 500, 28., INK), "middle", 1., name)}
        <rect x={x} y={y + 66.} width={w} height="2" fill="#DADCE0"/>
        <g transform={format!("translate({x} {})", y + 68.)}>{art}</g>
    </g>)
}

pub fn split(t: f32) -> Svgr<'static> {
    let pats = (0..3).map(|i| pattern_card(i, fade(t, PAT_AT[i], 0.22))).collect::<Vec<_>>();
    let kinds = (0..4).map(|i| kind_card(i, fade(t, KIND_AT + i as f32 * 0.28, 0.22))).collect::<Vec<_>>();
    stage(fframes::svgr!(<g>
        {text(720., 270., Type::new(SANS, 500, 56., INK).track(-0.5), "middle", 1., "Three ways to wire agents")}
        {pats}
        {kinds}
    </g>))
}

// ---------- section: "Single agent" ----------

pub fn section(_t: f32) -> Svgr<'static> {
    // A section card lands whole on the cut and holds: no build (as in the reference).
    stage(fframes::svgr!(<g>
        {colour_bar(117., 231., 1000., 6., [RED, BLUE, GREEN, YELLOW])}
        <text x="117" y="590" font-family={SANS} font-weight="500" font-size="96" letter-spacing="-1.5" fill={INK}>{"Single "}<tspan fill={BLUE}>{"agent"}</tspan></text>
    </g>))
}

// ---------- focus: "The same request can give a different plan" ----------

/// vo07 starts 0.2 s into the scene: "Verde" 2.76, "Lotus" 4.82, "Both" 6.88 (words.json).
const FOCUS_VO: f32 = LEAD_FOCUS;

struct Flow {
    t: f32,
    out: Vec<Svgr<'static>>,
}

impl Flow {
    /// An outlined box: the outline traces round in 0.4 s, the fill fades in under it, then the text.
    fn boxed(&mut self, at: f32, (x, y, w, h): (f32, f32, f32, f32), fill: &'static str, lines: Vec<Svgr<'static>>) {
        let (d, len) = round_rect(x, y, w, h, 22.);
        let (da, off) = dash(len, inout2(ramp(self.t, at, at + 0.4)));
        let bg = fade(self.t, at + 0.25, 0.2);
        let tx = fade(self.t, at + 0.4, 0.2);
        let d2 = d.clone();
        self.out.push(fframes::svgr!(<g>
            <path d={d2} fill={fill} opacity={bg}/>
            <path d={d} fill="none" stroke={INK} stroke-width="3.5" stroke-dasharray={da} stroke-dashoffset={off}/>
            <g opacity={tx}>{lines}</g>
        </g>));
    }

    /// An arrow drawn along `pts`, its head arriving with it.
    fn arrow(&mut self, at: f32, pts: &[(f32, f32)]) {
        let mut d = format!("M{} {}", pts[0].0, pts[0].1);
        let mut len = 0.;
        for w in pts.windows(2) {
            d += &format!(" L{} {}", w[1].0, w[1].1);
            len += ((w[1].0 - w[0].0).powi(2) + (w[1].1 - w[0].1).powi(2)).sqrt();
        }
        let p = inout2(ramp(self.t, at, at + 0.33));
        let (da, off) = dash(len, p);
        let (ex, ey) = pts[pts.len() - 1];
        let head = format!("M{} {} L{ex} {ey} L{} {}", ex - 15., ey - 12., ex - 15., ey + 12.);
        let ha = if self.t >= at + 0.33 { 1. } else { 0. };
        self.out.push(fframes::svgr!(<g>
            <path d={d} fill="none" stroke={INK} stroke-width="3" stroke-dasharray={da} stroke-dashoffset={off}/>
            <path d={head} fill="none" stroke={INK} stroke-width="3" stroke-linecap="round" stroke-linejoin="round" opacity={ha}/>
        </g>));
    }

    /// The filled agent node fades in whole.
    fn agent(&mut self, at: f32, y: f32, run: &str) {
        let a = fade(self.t, at, 0.25);
        let run = run.to_string();
        self.out.push(fframes::svgr!(<g opacity={a}>
            <rect x="520" y={y} width="300" height="128" rx="20" fill={FLOW_BLUE}/>
            {sparkle(565., y + 44., 13., "#FFFFFF")}
            {text(684., y + 55., Type::new(SANS, 700, 31., "#FFFFFF"), "middle", 1., "dinner agent")}
            {text(670., y + 93., Type::new(SANS, 400, 26., "#FFFFFF"), "middle", 1., run)}
        </g>));
    }

    /// The green check: the ring traces, then the tick.
    fn check(&mut self, at: f32, cy: f32) {
        let ring = 2. * std::f32::consts::PI * 30.;
        let (da, off) = dash(ring, inout2(ramp(self.t, at, at + 0.3)));
        let (tda, toff) = dash(41.1, inout2(ramp(self.t, at + 0.28, at + 0.46)));
        let tick = format!("M1698 {} l10 10 l18 -20", cy + 1.);
        // Hidden until it starts: a round cap on a zero-length dash still paints a dot.
        let shown = if self.t > at { 1. } else { 0. };
        let tick_shown = if self.t > at + 0.28 { 1. } else { 0. };
        self.out.push(fframes::svgr!(<g opacity={shown}>
            <circle cx="1712" cy={cy} r="30" fill="none" stroke={CHECK} stroke-width="4" transform={format!("rotate(-90 1712 {cy})")}
                stroke-dasharray={da} stroke-dashoffset={off}/>
            <path d={tick} fill="none" stroke={CHECK} stroke-width="5" stroke-linecap="round" stroke-linejoin="round" stroke-dasharray={tda} stroke-dashoffset={toff} opacity={tick_shown}/>
        </g>));
    }
}

fn plan(y: f32, label: &str, name: &str, time: &str) -> Vec<Svgr<'static>> {
    vec![
        text(1085., y + 54., Type::new(SANS, 400, 34., INK2), "middle", 1., label.to_string()),
        text(1085., y + 110., Type::new(SANS, 700, 40., INK), "middle", 1., name.to_string()),
        text(1085., y + 162., Type::new(SANS, 400, 34., INK2), "middle", 1., time.to_string()),
    ]
}

fn check_box(y: f32) -> Vec<Svgr<'static>> {
    vec![
        text(1475., y + 41., Type::new(SANS, 400, 27., INK), "middle", 1., "Check against"),
        text(1475., y + 74., Type::new(SANS, 400, 26., INK), "middle", 1., "the group\u{2019}s needs"),
    ]
}

pub fn focus(t: f32) -> Svgr<'static> {
    let v = FOCUS_VO;
    let verde = FOCUS_VERDE + v;
    let lotus = FOCUS_LOTUS + v;
    let both = FOCUS_BOTH + v;
    let mut f = Flow { t, out: Vec::new() };
    // The request, then run 1 to plan A ("Verde Kitchen" lands as its text appears).
    f.boxed(0.3, (100., 450., 300., 128.), "#EEF1F7", vec![
        text(250., 504., Type::new(SANS, 400, 27., INK), "middle", 1., "Same request"),
        text(250., 543., Type::new(SANS, 400, 26., INK), "middle", 1., "Same group"),
    ]);
    f.arrow(1.0, &[(400., 514.), (460., 514.), (460., 336.), (508., 336.)]);
    f.agent(1.4, 272., "run 1");
    f.arrow(1.8, &[(820., 336.), (888., 336.)]);
    f.boxed(verde - 0.45, (900., 242., 370., 192.), "#FFFFFF", plan(242., "plan A", "Verde Kitchen", "7:00 pm"));
    // Run 2 to plan B.
    f.arrow(lotus - 1.4, &[(460., 514.), (460., 704.), (508., 704.)]);
    f.agent(lotus - 1.0, 640., "run 2");
    f.arrow(lotus - 0.65, &[(820., 704.), (888., 704.)]);
    f.boxed(lotus - 0.45, (900., 610., 370., 192.), "#FFFFFF", plan(610., "plan B", "Lotus Table", "6:30 pm"));
    // "Both pass": each plan is checked, and both get a tick.
    f.arrow(both - 0.15, &[(1270., 338.), (1328., 338.)]);
    f.boxed(both + 0.15, (1340., 290., 270., 96.), "#FFFFFF", check_box(290.));
    f.arrow(both + 0.7, &[(1610., 338.), (1668., 338.)]);
    f.check(both + 1.0, 338.);
    f.arrow(both, &[(1270., 706.), (1328., 706.)]);
    f.boxed(both + 0.3, (1340., 658., 270., 96.), "#FFFFFF", check_box(658.));
    f.arrow(both + 0.85, &[(1610., 706.), (1668., 706.)]);
    f.check(both + 1.15, 706.);
    let title = fade(t, 0.17, 0.25);
    let body = f.out;
    fframes::svgr!(<g>
        <rect x="0" y="0" width="1920" height="1080" fill="#FFFFFF"/>
        {text(960., 150., Type::new(SANS, 700, 60., HEADLINE).track(-0.6), "middle", title, "The same request can give a different plan \u{2013} both can pass")}
        {body}
    </g>)
}
