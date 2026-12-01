# Learning activities

[Patient classification](patient_classification.ipynb) is a 30–45 minute exercise on patient independence and train/test leakage. Learners audit a high-scoring nearest-neighbor classifier, implement a patient-stratified split, run partition checks, and explain the revised result.

Open the notebook in Jupyter or VS Code with a Python 3.10+ kernel, launched anywhere inside this checkout. All required calculations use the standard library and the existing synthetic CSV under `benchmarks/targeted/leakage/`. No downloads or data-generation step are required. Matplotlib is optional; results also print as text. If you need a notebook interface, install JupyterLab in your own project environment and run `jupyter lab` from the repository root.

Start with the prediction prompts. Fill in the patient-ID sets and `split_by_patient`; the starter runs without pretending those tasks are complete. The checks grade partition integrity, not a target accuracy. Keep the classifier and feature columns fixed. Restart the kernel and run all before sharing.

Hints and a reference solution are at the end. Instructors can set `RUN_REFERENCE = True` to run the complete reference comparison. Keep it False and avoid exposing the answer section while learners attempt the exercise. Reference outputs are intentionally not saved in the distributed notebook.

This activity reuses the leakage benchmark data but is not another measured agent trial. A zero patient overlap check does not validate preprocessing, model selection, or deployment to new hospitals or time periods.

## Weather visualization

[Weather visualization](weather_visualization.ipynb) is an AI-assisted activity on scientific plotting, skill use, unit checks, missing data, and figure interpretation. **All learner setup and skill-installation instructions are on the [visualization activity website](../website/visualization.html#setup).** The notebook and simulated dataset are included here for download and local use; the activity is not a measured benchmark.
