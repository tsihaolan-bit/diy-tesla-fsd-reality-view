"""Independent held-out RGB-D score. Predictions use axial metres, zero for no support."""

import numpy as np
from PIL import Image

from .heldout import boundary, quantiles


def evaluate(pred, rgb, observed, original, output, tolerance=0.05):
    if (
        (rgb is None) != (original is None)
        or pred.shape != observed.shape
        or (
            rgb is not None
            and (rgb.shape != original.shape or rgb.shape != (*pred.shape, 3))
        )
        or not np.isfinite(pred).all()
        or not np.isfinite(observed).all()
        or np.any(pred < 0)
        or np.any(observed < 0)
        or tolerance <= 0
    ):
        raise ValueError("invalid registered optical-depth grids")
    ref, support = observed > 0, pred > 0
    common = ref & support
    residual = pred.astype(float) - observed
    behind = common & (residual > tolerance)
    foreground = common & (residual < -tolerance)
    visible = common & ~behind & ~foreground
    edge = boundary(
        ref.astype("uint8"), observed
    )  # both sides of >0.5 m jumps, valid neighbours
    metrics = {}
    for key, mask in dict(
        intersection=common,
        surface_agreement=visible,
        edge=edge & common,
        occluded=behind,
        foreground_conflict=foreground,
    ).items():
        error = np.abs(residual[mask])
        metrics[key] = dict(pixels=int(mask.sum()), **quantiles(error))
        if rgb is not None:
            metrics[key]["rgb_mae_8bit"] = (
                float(np.abs(rgb[mask].astype(float) - original[mask]).mean())
                if error.size else None
            )
        if error.size:
            y, x = np.unravel_index(
                np.where(mask, np.abs(residual), -1).argmax(), pred.shape
            )
            metrics[key]["witness"] = dict(
                x=int(x),
                y=int(y),
                predicted_m=float(pred[y, x]),
                observed_m=float(observed[y, x]),
            )
    total = pred.size
    masks = dict(
        support=support,
        unknown=~support,
        valid_reference=ref,
        intersection=common,
        agreement=visible,
        occluded=behind,
        foreground_conflict=foreground,
        edge=edge,
    )
    counts = {k: int(v.sum()) for k, v in masks.items()}
    for name, mask in masks.items():
        Image.fromarray(mask.astype("uint8") * 255).save(output / f"{name}.png")
    if rgb is not None:
        Image.fromarray(rgb).save(output / "geometry.png")
        Image.fromarray(original).save(output / "reference.png")
    np.save(output / "predicted-z.npy", pred, allow_pickle=False)
    return dict(
        pixels=total,
        counts=counts,
        fractions={k: v / total for k, v in counts.items()},
        intersection_over_valid_ref=float(common.sum() / ref.sum())
        if ref.any()
        else None,
        axial_tolerance_m=tolerance,
        groups=metrics,
    )
