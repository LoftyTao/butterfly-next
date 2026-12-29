# coding: utf-8
"""Non-blocking CLI jobs owned by one Grasshopper component and document."""
from __future__ import absolute_import

import json
import os
import tempfile
import threading

from . import bridge


# GH is only accessed on its UI thread. A worker holds a serialized request,
# not a mutable model or a reference to live input parameters.
_jobs = {}


def _cli_request(args, payload, ui):
    path = None
    try:
        if payload is not None:
            descriptor, path = tempfile.mkstemp(suffix='.json', prefix='bf_request_')
            os.close(descriptor)
            bridge.write_json_utf8(path, payload, indent=None)
            args = [path if token is None else token for token in args]
        response = bridge.run_butterfly_cli(args, parse_json=True, check=False, ui_mode=ui)
        data = response.get('data') or {}
        if response.get('returncode') or not data.get('ok'):
            if data.get('status') == 'stopped':
                raise ValueError('Study stopped. Completed sectors are saved. Run again to resume.')
            raise ValueError(data.get('error') or response.get('stderr') or response.get('stdout')
                             or 'Butterfly did not finish the request.')
        return data
    finally:
        if path and os.path.isfile(path):
            os.remove(path)


def _owner(component, doc):
    # File copies preserve DocumentID and InstanceGuid. RuntimeID distinguishes
    # two open documents so a preview in one cannot suppress the other's job.
    return (str(doc.RuntimeID), str(component.InstanceGuid))


def begin_evaluation(component):
    """Ignore a finished job after its live toggle or model has been disconnected."""
    if _jobs and hasattr(component, 'OnPingDocument'):
        doc = component.OnPingDocument()
        if doc is not None:
            job = _jobs.get(_owner(component, doc))
            if job is not None:
                job['active'] = False


def dispatch(component, args, payload, ui, label, progress_file=None, progress_text=None, fresh=False):
    """Run in background on the GH canvas, synchronously in a direct SDK call."""
    def request():
        actual = list(args)
        if fresh:
            # Allocate the run directory only after
            # matching the submitted parameters against an in-flight request.
            import uuid
            i = actual.index('--output-dir') + 1
            actual[i] = os.path.join(actual[i], 'run_' + uuid.uuid4().hex[:12])
        return _cli_request(actual, payload, ui)

    try:
        import Grasshopper as gh
        import Rhino
        import System
        doc = component.OnPingDocument()
    except (ImportError, AttributeError):
        doc = None
    if doc is None or not any(d == doc for d in gh.Instances.DocumentServer):
        return request()

    owner = _owner(component, doc)
    # Compare the actual submitted values, never publish a previous input's result.
    # Snapshot nested lists as well as the top-level dict. Compare serialized
    # requests so editing a model cannot mutate a pending job's identity.
    key = (tuple(args), json.dumps(payload, sort_keys=True, separators=(',', ':')), ui)
    job = _jobs.get(owner)
    if job is not None:
        if not job['ready']:
            job['active'] = True
            component.Message = label
            return None
        del _jobs[owner]
        if job['key'] == key:
            if job.get('error'):
                raise ValueError(job['error'])
            return job['data']

    job = {'key': key, 'ready': False, 'active': True}
    _jobs[owner] = job
    component.Message = label
    finished = threading.Event()

    def progress():
        previous = None
        while not finished.is_set():
            finished.wait(2.0)
            if finished.is_set():
                return
            try:
                stamp = os.path.getmtime(progress_file)
                if previous == stamp:
                    continue
                previous = stamp
                message = progress_text(progress_file)
                def show():
                    if (_jobs.get(owner) is job and job['active'] and not job['ready']
                            and component.OnPingDocument() == doc):
                        component.Message = message
                        component.OnDisplayExpired(False)
                Rhino.RhinoApp.InvokeOnUiThread(System.Action(show))
            except Exception:
                # The index can be absent during initial CLI startup.
                continue

    def refresh():
        if _jobs.get(owner) is not job:
            return
        if (not job['active'] or component.OnPingDocument() != doc
                or not any(d == doc for d in gh.Instances.DocumentServer)):
            _jobs.pop(owner, None)
            return
        # A hidden GH editor may never service its canvas schedule. Rhino
        # marshals this callback to the main thread, so expire directly when idle.
        if doc.SolutionDepth == 0:
            component.ExpireSolution(True)
        else:
            def expire(document):
                if _jobs.get(owner) is job and component.OnPingDocument() == document:
                    component.ExpireSolution(False)
            doc.ScheduleSolution(10, expire)
        if _jobs.get(owner) is job and not job['active']:
            _jobs.pop(owner, None)

    def worker():
        try:
            job['data'] = request()
        except Exception as exc:
            job['error'] = u'{}'.format(exc)
        finally:
            job['ready'] = True
            finished.set()
            Rhino.RhinoApp.InvokeOnUiThread(System.Action(refresh))

    if progress_file and progress_text:
        watcher = threading.Thread(target=progress)
        watcher.daemon = True
        watcher.start()
    thread = threading.Thread(target=worker)
    thread.daemon = True
    thread.start()
    return None
