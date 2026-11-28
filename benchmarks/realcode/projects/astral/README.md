# Field station observing planner

`plan_observations.py` works out when each of our stations is fully dark and where
the sun is at our calibration times. Solar positions come from a vendored copy of
the `astral` library (the `astral/` folder, Apache-2.0, see `astral/LICENSE`).

    python3 plan_observations.py
