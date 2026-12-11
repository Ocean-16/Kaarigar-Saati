"""Pinned official MMS-TTS language models; free local noncommercial inference."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import requests
from filelock import FileLock
from .speech import _models_dir

MODELS = {
    'en':('eng','c71de0fe7204c83f1c10820a7d696d0b450048ba'),
    'hi':('hin','1d83b223ec78e30b944f7d96bd117eb3d7023303'),
    'as':('asm','c9472cc5e1ea965e4b57c147426ed826197d3ae2'),
}
FILES = ('config.json','model.safetensors','special_tokens_map.json','tokenizer_config.json','vocab.json','README.md')


def download(languages=('en','hi','as')):
    root=_models_dir()/'mms';root.mkdir(parents=True,exist_ok=True)
    record=root/'manifest.json';manifest=json.loads(record.read_text()) if record.exists() else {}
    for language in languages:
        if language not in MODELS: raise ValueError('MMS is configured for en/hi/as only.')
        code,revision=MODELS[language]
        for name in FILES:
            url=f'https://huggingface.co/facebook/mms-tts-{code}/resolve/{revision}/{name}'
            path=root/language/name;path.parent.mkdir(parents=True,exist_ok=True)
            key=language+'/'+name;previous=manifest.get(key,{})
            if path.exists() and previous.get('url')==url and hashlib.sha256(path.read_bytes()).hexdigest()==previous.get('sha256'):
                print('Verified',key,flush=True);continue
            temporary=path.with_suffix(path.suffix+'.part')
            # Preserve partial files across connection failures. A server that
            # ignores Range must return the whole object, which replaces it.
            offset=temporary.stat().st_size if temporary.exists() else 0
            try:
                with requests.get(url,stream=True,timeout=(15,90),headers={'Range':f'bytes={offset}-'} if offset else {}) as response:
                    response.raise_for_status()
                    append=offset and response.status_code==206 and response.headers.get('Content-Range','').startswith(f'bytes {offset}-')
                    if response.status_code==206 and not append:
                        raise ValueError('The server returned an unexpected partial range; partial file retained.')
                    with temporary.open('ab' if append else 'wb') as output:
                        for chunk in response.iter_content(1024*1024):output.write(chunk)
                temporary.replace(path)
            except requests.RequestException:
                print('Download interrupted; partial file retained for a retry:',key,flush=True)
                raise
            # Independent language downloads serialize only their small manifest
            # updates. The model files are independent and can download in parallel.
            with FileLock(str(root/'manifest.lock')):
                manifest=json.loads(record.read_text()) if record.exists() else {}
                manifest[key]={'url':url,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'license':'CC-BY-NC-4.0'}
                pending=record.with_suffix(f'.{os.getpid()}.part')
                pending.write_text(json.dumps(manifest,indent=2)+'\n');pending.replace(record)
            print('Downloaded',key,flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--language',choices=('all','en','hi','as'),default='all')
    args=parser.parse_args();download(tuple(MODELS) if args.language=='all' else (args.language,))


if __name__=='__main__':main()
