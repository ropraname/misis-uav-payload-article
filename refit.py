"""Fit the risk model on development data and check its scores on unseen starts."""
import numpy as np
from scipy.optimize import minimize
from scipy.special import expit

from verify import read, GROUPS

FEATURES = ("margin early slack taper depth span delay gap vy vr y yaw "
            "tilt amplitude tube sigma").split()


def inputs(rows):
    return np.array([[float(r["x_" + k]) for k in FEATURES] for r in rows])


def predict(train, test, columns):
    x = inputs(train)[:, columns]
    mean = x.mean(axis=0)
    scale = x.std(axis=0).clip(min=1e-10)
    z = np.column_stack((np.ones(len(x)), (x - mean) / scale))
    y = np.array([int(r["rail_hit"]) for r in train])

    def loss(w):
        logits = z @ w
        # The intercept is not penalized.
        return (np.sum(np.logaddexp(0., logits) - y * logits) + 2 * (w[1:] @ w[1:]),
                z.T @ (expit(logits) - y) + 4 * np.r_[0., w[1:]])

    fit = minimize(loss, np.zeros(z.shape[1]), method="L-BFGS-B", jac=True,
                   options={"ftol": 1e-13, "gtol": 1e-8})
    if not fit.success:
        raise RuntimeError(fit.message)
    w = fit.x
    return expit(w[0] + ((inputs(test)[:, columns] - mean) / scale) @ w[1:])


def selected_contacts(rows, scores):
    hits = 0
    for group in GROUPS:
        indices = [i for i, r in enumerate(rows) if r["suite"] == group]
        indices.sort(key=lambda i: (scores[i], rows[i]["scenario_id"]))
        hits += sum(rows[i]["rail_hit"] for i in indices[:len(indices)*4//5])
    return hits


if __name__ == "__main__":
    dev = read("development")
    train = [r for r in dev if r["suite"] == "fit" and r["start_t"]]
    test = [r for r in read("admission") if r["start_t"]]
    assert len(train) == 396 and len(test) == 759
    assert {r["scenario_id"] for r in dev}.isdisjoint(r["scenario_id"] for r in test)
    np.testing.assert_allclose(inputs(test)[:, 0], [float(r["risk_B"]) for r in test])
    for n in (12, 14, 16):
        scores = predict(train, test, slice(n))
        print(n, "features:", selected_contacts(test, scores), "contacts")
    recorded = np.array([float(r["risk_U"]) for r in test])
    print("Maximum absolute score difference:", np.max(abs(scores - recorded)))
    np.testing.assert_allclose(scores, recorded, atol=1e-6, rtol=0)
