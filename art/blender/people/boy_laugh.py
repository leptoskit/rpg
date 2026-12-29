"""Fit the invented boy's laugh to two views of the same expression."""

import face
import numpy as np

# Near the corners the reference shows the opening, not the outer lip
# contour. Match the inner loop. Observations are in the 478 px angle
# crop and the full 1122 px front target, respectively.
OBS = {
    8: ((364, 546), (588, 995)),
    30: ((397, 369), (606, 671)),
    31: ((334, 383), (522, 690)),
    33: ((373, 396), (607, 710)),
    35: ((411, 367), (686, 683)),
    36: ((249, 325), (391, 559)),
    39: ((322, 322), (532, 570)),
    42: ((381, 311), (662, 562)),
    45: ((439, 297), (794, 550)),
    49: ((329, 429), (528, 766)),
    51: ((364, 422), (603, 755)),
    53: ((391, 413), (676, 762)),
    57: ((362, 490), (598, 895)),
    60: ((293, 445), (472, 783)),
    62: ((366, 434), (605, 776)),
    64: ((408, 421), (720, 772)),
    66: ((366, 472), (603, 860)),
}

ANGLE = (29, 0, 7.5, 2.65, 781, 337)
FRONT = (5.5, 0, 1.4, 4.78, 588, 551)

# Weight priors for ICT's paired and central channels. The baseline uses
# the scan displacements directly, without the adult smile corrective.
WEIGHTS = {
    "jawOpen": 0.29,
    "mouthSmile_L": 0.92,
    "mouthSmile_R": 0.84,
    "mouthUpperUp_L": 0.21,
    "mouthUpperUp_R": 0.19,
    "mouthLowerDown_L": 0.24,
    "mouthLowerDown_R": 0.24,
    "mouthStretch_L": 0.12,
    "mouthStretch_R": 0.12,
    "cheekRaiser_L": 0.27,
    "cheekRaiser_R": 0.25,
    "cheekSquint_L": 0.50,
    "cheekSquint_R": 0.46,
    "noseSneer_L": 0.1,
    "noseSneer_R": 0.08,
    "eyeSquint_L": 0.38,
    "eyeSquint_R": 0.38,
    "eyeBlink_L": 0.125,
    "eyeBlink_R": 0.125,
    "mouthRollUpper": 0.02,
}


def fit(neutral):
    ids = np.array(face.L)[list(OBS)]
    fields = np.stack([face.delta(k) for k in WEIGHTS], axis=-1)
    prior = np.array(list(WEIGHTS.values()))
    design = []
    target = []
    # A projected point constrains the final vertex to a ray. Solve in
    # millimetres so that the larger front picture has less influence.
    for view, (cam, weight) in enumerate(((ANGLE, 1.0), (FRONT, 0.72))):
        points = np.array(list(OBS.values()))[:, view, :].astype(float)
        if view == 0:
            points = points * (516 / 478) + [405, 0]
        xy = (points - cam[4:]) / [cam[3], -cam[3]]
        rot = face.rotation(*cam[:3])
        ray = rot[:2] + xy[:, :, None] * rot[2] / face.DISTANCE
        design.append((ray @ fields[ids]).reshape(-1, len(prior)) * weight)
        target.append((xy - (ray @ neutral[ids, :, None])[:, :, 0]).ravel() * weight)
    # Tikhonov regularisation penalises deviation from the scan blend
    # across every point on the surface, including those hidden in both
    # views. The prior also resolves near-identical channel pairs.
    movement = fields[:11248].reshape(-1, len(prior))
    penalty = (
        np.diag(np.full(len(prior), 5.0) ** 2) + 12 * movement.T @ movement / 11248
    )
    a, b = np.vstack(design), np.concatenate(target)
    lhs = a.T @ a + penalty
    rhs = a.T @ b + penalty @ prior
    # Bounded coordinate descent. Each diagonal includes the prior.
    limits = {"jawOpen": 0.34, "mouthRollUpper": 0.06}
    high = np.array([limits.get(key, 1.0) for key in WEIGHTS])
    w = prior.copy()
    for _ in range(80):
        for k in range(len(w)):
            w[k] = np.clip(w[k] + (rhs[k] - lhs[k] @ w) / lhs[k, k], 0, high[k])
    print("ICT laugh", dict(zip(WEIGHTS, w.round(3).tolist())))
    return fields @ w
