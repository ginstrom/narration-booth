# /// script
# requires-python = ">=3.11,<3.12"
# dependencies = [
#   "sound-tool[tts] @ git+https://github.com/ginstrom/sound-tool@b118078ecd4ca42846a26b02e7c95efa00143584",
#   "SudachiPy>=0.7", "SudachiDict-core",
# ]
# ///
"""Run the Office Species voice adapter in its own Python 3.11 environment."""
from pathlib import Path
import sys

from sound_tool.config import load_config, read_toml
from sound_tool.tts.base import RenderJob
from sound_tool.tts.chatterbox_multilingual import Engine
from sound_tool.voice import postprocess, write_wav
from sudachipy import dictionary

from japanese import spoken


def render(root, name, text, output):
    config = load_config(root)
    voice = read_toml(root / 'voices.toml')[name]
    engine = Engine()
    if (voice['engine'], voice['model'], voice['revision'], voice['language']) != (
            engine.name, engine.pin.repo, engine.pin.revision, 'ja'):
        raise ValueError('Office Species voice does not match the pinned Japanese engine')
    tokenizer = dictionary.Dictionary().tokenizer()
    job = RenderJob(text=spoken(tokenizer, text), emotion='neutral', intensity=0.5, seed=7,
                    voice=voice, reference_clip=root / voice['clips']['neutral'],
                    instruction=None, language='ja')
    pcm, rate = engine.render(job)
    write_wav(output, postprocess(pcm, rate, config), config.sample_rate)


if __name__ == '__main__':
    render(Path(sys.argv[1]), sys.argv[2], sys.stdin.read(), Path(sys.argv[3]))
