import json,pathlib,hashlib,sys
d=json.load(open(sys.argv[1]));r=pathlib.Path(d['source']);bad=[k for k,v in d['sha256'].items() if not (r/k).is_file() or hashlib.sha256((r/k).read_bytes()).hexdigest()!=v]
print('Source hash drift:',bad);sys.exit(bool(bad))
