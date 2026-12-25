import threading


class Cache:
    """small thread-safe LRU for parsed files"""

    def __init__(self, size):
        self.size, self.d, self.lock, self.making = size, {}, threading.Lock(), threading.RLock()

    def get(self, key, make):
        with self.lock:
            if key in self.d:
                self.d[key] = self.d.pop(key)
                return self.d[key]
        with self.making:                               # one at a time: ten readers of one large file must not parse it ten times
            with self.lock:
                if key in self.d:
                    return self.d[key]
            v = make()
            with self.lock:
                self.d[key] = v
                while len(self.d) > self.size:
                    self.d.pop(next(iter(self.d)))
            return v
