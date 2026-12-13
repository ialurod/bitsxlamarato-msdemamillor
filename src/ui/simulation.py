
from datetime import date

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import streamlit as st

from src.synthetic import (
    generate_weather,
    simulate_patient,
)

from src.evaluation import evaluate_model, calculate_metrics
from src.features import FEATURE_NAMES


@st.cache_data(show_spinner=False)
def get_simulation_weather(start_date, n_days):
    return generate_weather(start_date, n_days)


def render_simulation_tab():

    st.subheader("Simulació del model predictiu")

    st.caption(
        "Avalua la capacitat d'aprenentatge del model "
        "amb dades sintètiques i meteorologia històrica."
    )


    col1, col2 = st.columns(2)

    with col1:
        n_days = st.slider(
            "Dies de simulació",
            min_value=30,
            max_value=180,
            value=60,
            step=10,
        )

    with col2:
        n_simulations = st.number_input(
            "Nombre de simulacions",
            min_value=1,
            max_value=100,
            value=10,
            step=1,
        )

    start_date = st.date_input(
        "Data inicial",
        value=date(2026, 6, 1),
        max_value=date.today(),
        key="simulation_start_date",
    )

    random_seed = st.checkbox(
        "Llavor aleatòria",
        value=True,
    )

    if not random_seed:
        seed = st.number_input(
            "Llavor inicial",
            min_value=0,
            max_value=2**32 - 1,
            value=42,
            step=1,
        )

    run = st.button(
        "Executa la simulació",
        type="primary",
        use_container_width=True,
        key="run_simulation",
    )


    if run:

        from datetime import timedelta

        end_date = start_date + timedelta(days=n_days - 1)

        if end_date >= date.today():
            st.error(
                "La simulació necessita dates "
                "amb meteorologia històrica disponible."
            )
            return

        if random_seed:
            seed = int(
                np.random.default_rng().integers(0, 2**32)
            )

        rng = np.random.default_rng(int(seed))

        all_metrics = []

        progress = st.progress(0)

        try:
            with st.spinner("Obtenint dades meteorològiques..."):
                weather = get_simulation_weather(
                    start_date.isoformat(),
                    n_days,
                )

            for i in range(n_simulations):

                if i == 0:
                    patient_seed = int(seed)
                else:
                    patient_seed = int(
                        rng.integers(0, 2**32)
                    )

                records, true_weights = simulate_patient(
                    weather,
                    seed=patient_seed
                )

                results, mu_history, cov_history = evaluate_model(
                    records, weather
                )

                metrics = calculate_metrics(results)
                metrics["seed"] = patient_seed

                all_metrics.append(metrics)

                if i == 0:
                    first_results = results.copy()
                    first_mu_history = mu_history.copy()
                    first_cov_history = cov_history.copy()
                    first_true_weights = true_weights.copy()

                progress.progress(
                    (i + 1) / n_simulations
                )

        except Exception as exc:
            progress.empty()
            st.error(f"Error durant la simulació: {exc}")
            return

        progress.empty()

        st.session_state["simulation_output"] = {
            "metrics": pd.DataFrame(all_metrics),
            "results": first_results,
            "mu_history": first_mu_history,
            "cov_history": first_cov_history,
            "n_days": n_days,
            "n_simulations": n_simulations,
            "seed": int(seed),
            "true_weights": first_true_weights,
        }


    if "simulation_output" not in st.session_state:
        return

    output = st.session_state["simulation_output"]

    metrics = output["metrics"]
    results = output["results"]
    mu_history = output["mu_history"]
    cov_history = output["cov_history"]
    true_weights = output["true_weights"]

    adaptive_mae = metrics["adaptive_mae"].mean()
    static_mae = metrics["static_mae"].mean()
    baseline_mae = metrics["baseline_mae"].mean()

    improvement_baseline = (
        100 * (1 - adaptive_mae / baseline_mae)
        if baseline_mae > 0 else np.nan
    )

    improvement_static = (
        100 * (1 - adaptive_mae / static_mae)
        if static_mae > 0 else np.nan
    )

    coverage = metrics["coverage"].mean() * 100

    st.divider()

    st.subheader("Resultats globals")

    st.caption(
        f"{output['n_simulations']} simulacions de "
        f"{output['n_days']} dies · "
        f"Llavor inicial: {output['seed']}"
    )


    col1, col2, col3 = st.columns(3)

    col1.metric(
        "MAE adaptatiu",
        f"{adaptive_mae:.3f}",
    )

    col2.metric(
        "MAE estàtic",
        f"{static_mae:.3f}",
    )

    col3.metric(
        "MAE baseline",
        f"{baseline_mae:.3f}",
    )

    col1, col2, col3 = st.columns(3)

    col1.metric(
        "Millora vs. baseline",
        f"{improvement_baseline:.1f}%",
    )

    col2.metric(
        "Millora vs. estàtic",
        f"{improvement_static:.1f}%",
    )

    col3.metric(
        "Cobertura predictiva",
        f"{coverage:.1f}%",
    )


    st.subheader("Comparació dels models")

    comparison = pd.DataFrame({
        "Model": [
            "Persistència",
            "Bayesià estàtic",
            "Bayesià adaptatiu",
        ],
        "MAE": [
            baseline_mae,
            static_mae,
            adaptive_mae,
        ],
    })

    fig, ax = plt.subplots(figsize=(8, 3))

    bars = ax.barh(
        comparison["Model"],
        comparison["MAE"],
        color=["#94a3b8", "#64748b", "#0d9488"],
    )

    ax.bar_label(bars, fmt="%.3f", padding=5)

    ax.set_xlabel("Error absolut mitjà (MAE)")
    ax.set_xlim(0, comparison["MAE"].max() * 1.25)
    ax.invert_yaxis()

    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    fig.tight_layout()

    st.pyplot(fig)
    plt.close(fig)


    st.subheader("Evolució del benestar")

    st.caption(
        "Trajectòria de la primera simulació."
    )

    days = np.arange(2, len(results) + 2)

    show_static = st.checkbox(
        "Mostra el model estàtic",
        value=False,
    )

    show_baseline = st.checkbox(
        "Mostra el model de persistència",
        value=False,
    )

    fig, ax = plt.subplots(figsize=(12, 5))

    ax.plot(
        days,
        results["actual"],
        color="black",
        label="Benestar real simulat",
    )

    ax.plot(
        days,
        results["prediction"],
        color="royalblue",
        label="Predicció adaptativa",
    )

    ax.fill_between(
        days,
        np.clip(results["lower"], 1, 9.5),
        np.clip(results["upper"], 1, 9.5),
        color="royalblue",
        alpha=0.15,
        label="Interval predictiu nominal del 95%",
    )

    if show_static:
        ax.plot(
            days,
            results["static_prediction"],
            color="orange",
            linestyle="--",
            label="Model estàtic",
        )

    if show_baseline:
        ax.plot(
            days,
            results["baseline"],
            color="grey",
            linestyle=":",
            label="Persistència",
        )

    ax.set_xlabel("Dia")
    ax.set_ylabel("Benestar")
    ax.set_ylim(0, 10)
    ax.legend()
    ax.grid(alpha=0.2)

    fig.tight_layout()

    st.pyplot(fig)
    plt.close(fig)


    st.subheader("Aprenentatge dels coeficients")

    feature = st.selectbox(
        "Variable",
        FEATURE_NAMES,
        index=6,
    )

    idx = FEATURE_NAMES.index(feature)

    means = mu_history[:, idx]

    stds = np.sqrt(
        np.maximum(cov_history[:, idx, idx], 0)
    )

    observations = np.arange(len(means))

    fig, ax = plt.subplots(figsize=(10, 4))

    ax.plot(
        observations,
        means,
        color="royalblue",
        label="Coeficient estimat",
    )

    ax.fill_between(
        observations,
        means - 1.96 * stds,
        means + 1.96 * stds,
        color="royalblue",
        alpha=0.15,
        label="Interval de credibilitat del 95%",
    )

    ax.axhline(
        true_weights[idx],
        color="black",
        linestyle="--",
        label="Coeficient real simulat",
    )

    ax.set_xlabel("Observacions")
    ax.set_ylabel("Coeficient")
    ax.legend()
    ax.grid(alpha=0.2)

    fig.tight_layout()

    st.pyplot(fig)
    plt.close(fig)


    coefficients = pd.DataFrame({
        "Variable": FEATURE_NAMES,
        "Prior": mu_history[0],
        "Posterior": mu_history[-1],
        "Real simulat": true_weights,
        "SD inicial": np.sqrt(
            np.maximum(np.diag(cov_history[0]), 0)
        ),
        "SD posterior": np.sqrt(
            np.maximum(np.diag(cov_history[-1]), 0)
        ),
    })

    with st.expander("Taula de coeficients"):
        st.dataframe(
            coefficients.round(3),
            hide_index=True,
            use_container_width=True,
        )


    if len(metrics) > 1:

        st.subheader("Robustesa entre simulacions")

        wins_baseline = (
            metrics["adaptive_mae"]
            < metrics["baseline_mae"]
        ).mean() * 100

        wins_static = (
            metrics["adaptive_mae"]
            < metrics["static_mae"]
        ).mean() * 100

        col1, col2 = st.columns(2)

        col1.metric(
            "Simulacions millors que baseline",
            f"{wins_baseline:.0f}%",
        )

        col2.metric(
            "Simulacions millors que estàtic",
            f"{wins_static:.0f}%",
        )

        fig, ax = plt.subplots(figsize=(8, 4))

        ax.boxplot([
            metrics["baseline_mae"],
            metrics["static_mae"],
            metrics["adaptive_mae"],
        ])

        ax.set_xticks(
            [1, 2, 3],
            ["Persistència", "Estàtic", "Adaptatiu"],
        )

        ax.set_ylabel("MAE")
        ax.grid(axis="y", alpha=0.2)

        fig.tight_layout()

        st.pyplot(fig)
        plt.close(fig)

    with st.expander("Resultats de totes les simulacions"):
        st.dataframe(
            metrics.round(3),
            hide_index=True,
            use_container_width=True,
        )

    st.download_button(
        "Descarrega els resultats (CSV)",
        data=metrics.to_csv(index=False),
        file_name="simulation_metrics.csv",
        mime="text/csv",
    )

    st.info(
        "Experiment amb dades sintètiques i meteorologia "
        "històrica. Els resultats demostren el funcionament "
        "de l'algorisme, però no constitueixen una "
        "validació clínica."
    )
