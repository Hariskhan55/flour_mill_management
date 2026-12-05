from . import models
from . import wizard


def _fms_post_init(env):
    env["res.company"]._fms_schedule_pakistan_setup()
