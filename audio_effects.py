"""Effets audio de base en numpy pur (mono, échantillons float)."""

from __future__ import annotations

import numpy as np


def _validate_samples(samples: np.ndarray) -> np.ndarray:
    """Valide et convertit un signal en tableau mono float64."""
    array = np.asarray(samples, dtype=np.float64)
    if array.ndim != 1:
        raise ValueError("Le signal doit être un tableau mono (1 dimension).")
    if array.size == 0:
        raise ValueError("Le signal ne doit pas être vide.")
    if not np.all(np.isfinite(array)):
        raise ValueError("Le signal contient des valeurs non finies (NaN ou inf).")
    return array


def _validate_sample_rate(sample_rate: int) -> int:
    if not isinstance(sample_rate, (int, np.integer)) or sample_rate <= 0:
        raise ValueError("La fréquence d’échantillonnage doit être un entier positif.")
    return int(sample_rate)


def default_eq_cutoffs(sample_rate: int) -> tuple[float, float]:
    """Choisit des coupures valides même pour un WAV à faible taux d’échantillonnage."""
    rate = _validate_sample_rate(sample_rate)
    high_cutoff = min(2000.0, rate * 0.45)
    low_cutoff = min(500.0, high_cutoff * 0.5)
    return low_cutoff, high_cutoff


def _db_to_linear(gain_db: float) -> float:
    return float(10.0 ** (gain_db / 20.0))


def _lowpass(samples: np.ndarray, sample_rate: int, cutoff: float) -> np.ndarray:
    """Filtre passe-bas du premier ordre (réponse impulsionnelle exponentielle)."""
    if cutoff >= sample_rate / 2:
        return samples.copy()
    alpha = 1.0 - np.exp(-2.0 * np.pi * cutoff / sample_rate)
    result = np.empty_like(samples)
    acc = 0.0
    for index, value in enumerate(samples):
        acc += alpha * (value - acc)
        result[index] = acc
    return result


def simple_eq(
    samples: np.ndarray,
    sample_rate: int,
    low_gain_db: float = 0.0,
    mid_gain_db: float = 0.0,
    high_gain_db: float = 0.0,
    low_cutoff: float = 500.0,
    high_cutoff: float = 2000.0,
) -> np.ndarray:
    """EQ simple en 3 bandes (graves / médiums / aigus).

    Les bandes sont séparées par deux filtres passe-bas du premier ordre.
    Les gains sont exprimés en décibels ; 0 dB laisse le signal inchangé.
    """
    array = _validate_samples(samples)
    rate = _validate_sample_rate(sample_rate)
    if not (0 < low_cutoff < high_cutoff < rate / 2):
        raise ValueError(
            "Les fréquences de coupure doivent vérifier 0 < low_cutoff < "
            "high_cutoff < sample_rate / 2."
        )

    low_band = _lowpass(array, rate, low_cutoff)
    high_band = array - _lowpass(array, rate, high_cutoff)
    mid_band = array - low_band - high_band

    result = (
        low_band * _db_to_linear(low_gain_db)
        + mid_band * _db_to_linear(mid_gain_db)
        + high_band * _db_to_linear(high_gain_db)
    )
    return result.astype(np.float32)


def compressor(
    samples: np.ndarray,
    sample_rate: int,
    threshold: float = 0.5,
    ratio: float = 4.0,
    attack: float = 0.01,
    release: float = 0.1,
) -> np.ndarray:
    """Compresseur dynamique avec détecteur d’enveloppe et lissage attack/release.

    threshold : niveau (0–1) au-dessus duquel la compression s’applique.
    ratio     : rapport de compression (1 = aucune compression).
    attack / release : temps de lissage en secondes.
    """
    array = _validate_samples(samples)
    rate = _validate_sample_rate(sample_rate)
    if not 0.0 < threshold <= 1.0:
        raise ValueError("Le seuil doit être dans l’intervalle ]0, 1].")
    if ratio < 1.0:
        raise ValueError("Le ratio doit être supérieur ou égal à 1.")
    if attack <= 0 or release <= 0:
        raise ValueError("Les temps d’attaque et de relâchement doivent être positifs.")

    attack_alpha = 1.0 - np.exp(-1.0 / (attack * rate))
    release_alpha = 1.0 - np.exp(-1.0 / (release * rate))

    envelope = 0.0
    gains = np.empty_like(array)
    for index, value in enumerate(array):
        level = abs(value)
        alpha = attack_alpha if level > envelope else release_alpha
        envelope += alpha * (level - envelope)
        detector = max(level, envelope)
        if detector > threshold:
            over_db = 20.0 * np.log10(detector / threshold)
            reduction_db = over_db * (1.0 - 1.0 / ratio)
            gains[index] = 10.0 ** (-reduction_db / 20.0)
        else:
            gains[index] = 1.0
    return (array * gains).astype(np.float32)


def reverb(
    samples: np.ndarray,
    sample_rate: int,
    decay: float = 0.5,
    mix: float = 0.3,
    delays_ms: tuple[int, ...] = (37, 43, 53, 71),
) -> np.ndarray:
    """Réverbération simple par échos multiples décroissants.

    decay : facteur de décroissance par écho (0–1).
    mix   : proportion de signal réverbéré dans le résultat (0–1).
    """
    array = _validate_samples(samples)
    rate = _validate_sample_rate(sample_rate)
    if not 0.0 <= decay < 1.0:
        raise ValueError("Le decay doit être dans l’intervalle [0, 1[.")
    if not 0.0 <= mix <= 1.0:
        raise ValueError("Le mix doit être dans l’intervalle [0, 1].")
    if not delays_ms or any(delay <= 0 for delay in delays_ms):
        raise ValueError("Les délais doivent être des entiers positifs non vides.")

    wet = np.zeros_like(array)
    for tap, delay_ms in enumerate(delays_ms, start=1):
        delay = int(rate * delay_ms / 1000)
        if delay >= array.size:
            continue
        gain = decay ** tap
        wet[delay:] += array[:-delay] * gain

    result = array * (1.0 - mix) + wet * mix
    return result.astype(np.float32)


def noise_gate(
    samples: np.ndarray,
    sample_rate: int,
    threshold: float = 0.01,
    attack: float = 0.005,
    release: float = 0.05,
) -> np.ndarray:
    """Noise gate : atténue les passages sous le seuil avec lissage.

    threshold : niveau (0–1) en dessous duquel le signal est coupé.
    attack / release : temps de transition en secondes.
    """
    array = _validate_samples(samples)
    rate = _validate_sample_rate(sample_rate)
    if not 0.0 < threshold < 1.0:
        raise ValueError("Le seuil doit être dans l’intervalle ]0, 1[.")
    if attack <= 0 or release <= 0:
        raise ValueError("Les temps d’attaque et de relâchement doivent être positifs.")

    attack_alpha = 1.0 - np.exp(-1.0 / (attack * rate))
    release_alpha = 1.0 - np.exp(-1.0 / (release * rate))

    gain = 0.0
    gains = np.empty_like(array)
    for index, value in enumerate(array):
        target = 1.0 if abs(value) >= threshold else 0.0
        alpha = attack_alpha if target > gain else release_alpha
        gain += alpha * (target - gain)
        gains[index] = gain
    return (array * gains).astype(np.float32)
