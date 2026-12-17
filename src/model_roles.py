"""Load only the model roles required by the selected strategy."""
def required_roles(strategy):
    if strategy == 'mono_a':
        return ('writer',)
    if strategy == 'mono_b':
        return ('verifier',)
    if strategy in {'routing', 'cascade'}:
        return ('writer', 'verifier')
    raise ValueError('unsupported_strategy')


def activate_roles(workers, strategy):
    needed = required_roles(strategy)
    for role, worker in workers.items():
        if role not in needed and worker.alive():
            worker.close()
    return needed
