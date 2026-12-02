"""Native KOMPAS rectangles with geometric links and driving dimension variables.

Contract: ``api.app`` is typed API5 KompasObject; ``api.as5(name, obj)`` and
``api.as7(name, obj)`` query the installed type libraries; ``api.c(name)`` resolves
their constants. Call add_rectangle only inside the sketch's BeginEdit/EndEdit
scope: TransferReference(..., 0) deliberately uses the current sketch document.

This module has NOT been run against KOMPAS on Windows. Incompatible COM calls
raise an error; there is no frozen-geometry or fixed-length substitute.

Official SDK sources (API5/API7 Automation, not the separate KsAPI interfaces):
https://help.ascon.ru/KOMPAS_SDK/24/ru-RU/ksdocument2d_kssetobjconstraint.html
https://help.ascon.ru/KOMPAS_SDK/24/ru-RU/lindimension_example.html
https://help.ascon.ru/KOMPAS_SDK/24/ru-RU/newconstraint_example.html
https://help.ascon.ru/KOMPAS_SDK/24/ru-RU/iparametriticconstraint_value.html
https://help.ascon.ru/KOMPAS_SDK/24/ru-RU/iparametriticconstraint_variable.html
https://help.ascon.ru/KOMPAS_SDK/24/ru-RU/isketch_constraintsstate.html
https://help.ascon.ru/KOMPAS_SDK/24/ru-RU/ksconstraintsstateenum.html
https://help.ascon.ru/KOMPAS_SDK/25/ru-RU/kompasobject_transferinterface.html
"""

import math
import re
import uuid


def _nonnull(value, context):
    if value is None:
        raise RuntimeError(context + ': COM returned a null interface')
    return value


def _success(value, context):
    if not value:
        raise RuntimeError(context + ': KOMPAS returned failure (' + repr(value) + ')')


def _param(api, enum_name, interface):
    value = api.app.GetParamStruct(api.c(enum_name))
    result = api.as5(interface, _nonnull(value, enum_name))
    # Init clears a newly allocated parameter structure, not sketch geometry.
    initialized = result.Init()
    if initialized is not None:
        _success(initialized, interface + '.Init')
    return result


def _constraint5(api, drawing, reference, kind, *, index=0, partner=0,
                 partner_index=0):
    par = _param(api, 'ko_ConstraintParam', 'ksConstraintParam')
    par.constrType = api.c(kind)
    par.index = index
    par.partner = partner
    par.partnerIndex = partner_index
    result = drawing.ksSetObjConstraint(reference, par)
    _success(result, '{} on object {}'.format(kind, reference))


def _object7(api, reference, interface):
    transferred = api.app.TransferReference(int(reference), 0)
    return api.as7(interface, _nonnull(transferred, 'TransferReference({})'.format(reference)))


def _constraint7(api, obj, kind, **properties):
    created = obj.NewConstraint()
    constraint = api.as7('IParametriticConstraint', _nonnull(created, kind + '.NewConstraint'))
    constraint.ConstraintType = api.c(kind)
    for name, value in properties.items():
        setattr(constraint, name, value)
    _success(constraint.Create(), kind + '.Create')
    if not constraint.Valid:
        raise RuntimeError(kind + ': created constraint is not valid')
    return constraint


def _dimension(api, drawing, start, end, *, vertical, line_ref, variable, value):
    """Create a visible size, associate it with one segment, then make it driving."""
    par = _param(api, 'ko_LDimParam', 'ksLDimParam')
    source = api.as5('ksLDimSourceParam', _nonnull(par.GetSPar(), 'LDim.GetSPar'))
    source.ps = 1 if vertical else 0
    source.x1, source.y1 = start
    source.x2, source.y2 = end
    source.basePoint = 1
    source.dx = 8.0 if vertical else 0.0
    source.dy = 0.0 if vertical else -8.0
    _success(par.SetSPar(source), 'LDim.SetSPar')

    text = api.as5('ksDimTextParam', _nonnull(par.GetTPar(), 'LDim.GetTPar'))
    text.bitFlag = api.c('_AUTONOMINAL')
    text.sign = 0
    _success(par.SetTPar(text), 'LDim.SetTPar')

    rendering = api.as5('ksDimDrawingParam', _nonnull(par.GetDPar(), 'LDim.GetDPar'))
    rendering.textPos = 0
    rendering.textBase = 0
    rendering.pl1 = 0
    rendering.pl2 = 0
    rendering.pt1 = 1
    rendering.pt2 = 1
    rendering.shelfDir = 0
    _success(par.SetDPar(rendering), 'LDim.SetDPar')

    reference = drawing.ksLinDimension(par)
    _success(reference, 'ksLinDimension({})'.format(variable))
    dimension = _object7(api, reference, 'IDrawingObject1')
    partner = _object7(api, line_ref, 'IDrawingObject')
    # A single segment supplies the endpoints of its own length dimension.
    # Passing a dispatch directly is documented; SAFEARRAY is needed for two
    # separate geometric partners, e.g. an angle between two segments.
    _constraint7(api, dimension, 'ksCAssociation', Partner=partner)
    _constraint7(api, dimension, 'ksCFixedDim')
    _constraint7(api, dimension, 'ksCDimWithVariable', Variable=variable, Value=float(value))
    return {'reference': int(reference), 'variable': variable, 'value': float(value),
            'constraint_count': 3}


def add_rectangle(api, drawing, rect, name_prefix):
    """Add four linked segments, one anchor and two real driving dimensions.

    ``rect`` is (x, y, width, height), in millimetres. The anchor constrains only
    the first corner; width and height remain editable through dimension
    variables. No Block, FixedLength or whole-sketch fixation is used. Returned
    counts describe successfully created constraints, not a measured DOF count;
    call get_sketch_state after completing the sketch to check its solver state.
    """
    stage = 'validate input'
    context = str(name_prefix)
    try:
        x, y, width, height = map(float, rect)
        if not all(math.isfinite(v) for v in (x, y, width, height)):
            raise ValueError('rectangle values must be finite')
        if width <= 0 or height <= 0:
            raise ValueError('rectangle width and height must be positive')
        prefix = re.sub('[^A-Za-z0-9_]', '_', context)[:24]
        # A generated ASCII prefix avoids invalid/duplicate KOMPAS variable
        # names even when callers reuse a Russian label or a rectangle index.
        unique = 'R_' + prefix + '_' + uuid.uuid4().hex[:12]
        points = [(x, y), (x + width, y),
                  (x + width, y + height), (x, y + height)]
        stage = 'create four segments'
        references = []
        for index in range(4):
            reference = drawing.ksLineSeg(*points[index], *points[(index + 1) % 4], 1)
            _success(reference, 'ksLineSeg({})'.format(index))
            references.append(int(reference))

        stage = 'link coincident corners'
        for index in range(4):
            _constraint5(api, drawing, references[index], 'ksCMergePoints',
                         index=1, partner=references[(index + 1) % 4], partner_index=0)

        stage = 'constrain horizontal and vertical sides'
        for index, reference in enumerate(references):
            _constraint5(api, drawing, reference,
                         'ksCHorizontal' if index % 2 == 0 else 'ksCVertical')

        stage = 'anchor first corner'
        _constraint5(api, drawing, references[0], 'ksCFixedPoint', index=0)

        stage = 'create driving width'
        width_dim = _dimension(api, drawing, points[0], points[1], vertical=False,
                               line_ref=references[0], variable=unique + '_W', value=width)
        stage = 'create driving height'
        height_dim = _dimension(api, drawing, points[1], points[2], vertical=True,
                                line_ref=references[1], variable=unique + '_H', value=height)
        return {'name_prefix': context, 'rectangle_mm': [x, y, width, height],
                'line_refs': references,
                'dimension_refs': [width_dim['reference'], height_dim['reference']],
                'dimensions': {'width': width_dim, 'height': height_dim},
                'constraint_count': 15, 'geometric_constraint_count': 9,
                'dimension_constraint_count': 6}
    except Exception as exc:
        raise RuntimeError('Rectangle {!r}, stage {!r}: {}'.format(context, stage, exc)) from exc


def get_sketch_state(api, entity):
    """Read the real API7 ISketch solver status (available from KOMPAS v22).

    Unknown/underconstrained/redundant states are returned as such. An absent
    ISketch interface or unavailable property raises RuntimeError; a successful
    model operation is never used as a proxy for a fully defined sketch.
    """
    try:
        # objNewType=0 is explicitly documented: obtain the base API7 interface,
        # then QueryInterface the required ISketch through api.as7.
        converted = api.app.TransferInterface(entity, api.c('ksAPI7Dual'), 0)
        sketch = api.as7('ISketch', _nonnull(converted, 'TransferInterface(ISketch)'))
        state = int(sketch.ConstraintsState)
        fully = int(api.c('ksStateWellConstrained'))
        labels = {
            int(api.c('ksStateUnknown')): 'unknown',
            fully: 'fully_constrained',
            int(api.c('ksStateUnderConstrained')): 'under_constrained',
            int(api.c('ksStateUnresolvedRedundancy')): 'unresolved_redundancy',
        }
        return {'raw_state': state, 'state': labels.get(state, 'unrecognised'),
                'fully_constrained': state == fully}
    except Exception as exc:
        raise RuntimeError('Cannot verify sketch ConstraintsState through API7 ISketch: ' + str(exc)) from exc
