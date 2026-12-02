import json
from .runtime import catalog

if __name__ == '__main__':
    print(json.dumps(catalog(), indent=2))
