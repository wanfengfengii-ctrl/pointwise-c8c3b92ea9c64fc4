from dataclasses import dataclass

from lesson.templates import ClassroomData


@dataclass(frozen=True)
class SampleStep:
    via: str
    action: str
    body: dict
    terminal: str | None
    save: str | None


def read_sample_steps(data: ClassroomData):
    return tuple(
        SampleStep(step['via'], step['action'], step.get('body', {}), step.get('terminal'), step.get('save'))
        for step in data.steps
    )


def _resolve(value, results):
    if isinstance(value, dict):
        if set(value) == {'ref'}:
            result_name, key = value['ref'].split('.', 1)
            return results[result_name][key]
        return {key: _resolve(item, results) for key, item in value.items()}
    if isinstance(value, list):
        return [_resolve(item, results) for item in value]
    return value


def run_classroom_day(data, send, local):
    results = {}
    paused = False
    gateways = {'http': send, 'local': local}
    for step in read_sample_steps(data):
        if step.via == 'control':
            if step.action not in ('pause', 'resume'):
                raise ValueError(f'unknown delivery control {step.action}')
            paused = step.action == 'pause'
            continue
        if paused and step.action == 'deliver':
            raise ValueError('resume delivery before sending the offline order')
        response = gateways[step.via](step.action, _resolve(step.body, results), step.terminal)
        if step.save is not None:
            if step.save in results:
                raise ValueError(f'duplicate sample result name {step.save}')
            results[step.save] = response
    return results
