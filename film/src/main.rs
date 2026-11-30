//! `google-stage render` writes output/google-stage-master.mkv (lossless FFV1 + the audio mix); tools/encode.sh makes
//! the MP4. `frame 9s,25s -o dir`, `strip` and `render 22s..30s` come from the FFrames CLI.
use std::path::Path;
use std::process::ExitCode;

use fframes::cli::Renderer;
use fframes::{AudioMixOptions, CombinedMediaProvider, EncoderOptions, LimiterOptions, MediaDirectory, MediaProvider, RenderOptions, cli};
use fframes_skia_renderer::{SkiaPipelineConfig, cli::SkiaRenderers};
use google_stage::{Film, FilmMedia};

fn run() -> Result<ExitCode, Box<dyn std::error::Error>> {
    let media = FilmMedia::new()?;
    let root = Path::new(env!("CARGO_MANIFEST_DIR"));
    let runtime = MediaDirectory::read_folder(root.join("runtime-media"))?;
    let runtime_media = runtime.process_media_source()?;
    let all = CombinedMediaProvider::from([&media as &dyn MediaProvider, &runtime_media]);
    let film = Film::new();
    Ok(cli::new(
        &film,
        RenderOptions {
            media: Some(&all),
            video_encoder_options: EncoderOptions { preferred_encoder: Some("ffv1"), ..Default::default() },
            audio_mix: AudioMixOptions {
                master_gain_db: 1.,
                limiter: Some(LimiterOptions { ceiling_db: -1., lookahead_ms: 5., release_ms: 120. }),
                ..Default::default()
            },
            ..Default::default()
        },
    )
    .default_output(root.join("output/google-stage-master.mkv"))
    // Skia on the CPU unless --renderer says otherwise: text and shapes land on sub-pixel positions, so slow
    // camera moves glide instead of stepping a whole pixel at a time.
    .renderers(SkiaRenderers { default: Some(Renderer::SkiaCpu), pipeline: SkiaPipelineConfig::default() })
    .run())
}

fn main() -> ExitCode {
    match run() {
        Ok(code) => code,
        Err(error) => {
            eprintln!("google-stage: {error}");
            ExitCode::FAILURE
        }
    }
}
