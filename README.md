# Ricks Clips Animation Shorts

2D cut-out characters with expressive faces, acting inside a lit 3D world under a camera that never stops moving. Script to finished Short, rendered in **Blender**.

## See what you get

<img src="media/demo-v7.gif" width="270" alt="A Short made with this skill">

### Side by side with a reference channel

<img src="media/comparison-v7.jpg" width="900" alt="Frames from this skill compared with frames from Ricks Clips">

<sub>Bottom row: frames from Rick's Clips on YouTube, shown for comparison only. All rights belong to the creator. Not affiliated.</sub>

## What's inside
- Script writer (`references/script-playbook.md`) and directing guide (`references/directing-guide.md`)
- Cut-out characters with emoji-range emotions
- Golden-hour 3D world and a camera that never stops: big push-ins and crane-outs that land on the stressed word
- Lively acting: bendy arms, squash-and-stretch takes, blinks, lip sync, camera impacts, story-driven transitions
- Word-by-word captions, 1080x1920

## What it runs on
- **Renders in Blender 4.5**, **Cycles** (GPU, denoised) by default; `--look v5` switches to the older EEVEE look
- Photo textures, props and sky maps from [Poly Haven](https://polyhaven.com) (CC0), downloaded on request with `src/skill/polyhaven.py`
- Python for voice timing, captions and tools

## How to use it

1. Download this repo (**Code > Download ZIP**, or `git clone`).
2. Open the folder in [Claude Code](https://claude.com/claude-code), or copy it into `.claude/skills/ricksclips-animation-shorts/` in your own project.
3. Run the setup:
```bash
bash setup.sh
python tools/verify.py
```
4. Ask Claude something like:
> Make a cut-out Short about a guy opening his exam results.

It's a whole kit and not a single prompt file: the code, rules and lessons ship together, so your Claude starts from a pipeline that has already made videos.

## License

Code and docs are [MIT](LICENSE). Sample media, reference frames and third-party assets belong to their respective owners and are not covered by it.
