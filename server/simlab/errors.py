class Fail(Exception):
    """An error the user may see: status, message and an optional hint."""

    def __init__(self, status, error, hint=None, **extra):
        super().__init__(error)
        self.status, self.error, self.hint, self.extra = status, error, hint, extra

    def body(self):
        return {'error': self.error, **({'hint': self.hint} if self.hint else {}), **self.extra}


class NotPrepared(Fail):
    def __init__(self):
        super().__init__(409, 'this source is not prepared yet', 'POST /api/sources/:id/prepare first',
                         code='not_prepared')
