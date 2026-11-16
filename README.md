# rail-heat-delay-model

Code for the paper *Where the Rules Apply: The Cost of Heat Slow Orders on U.S. Freight Rail*
(L. Reeves, S. Chuprov, G. Ali, G. Gutierrez, K. Lopez and C. Tarawneh; submitted to IEEE INNOVARail 2027).

The model prices heat slow-order rules (temperature thresholds and the speed response at each one)
as annual train delay-minutes and dollars for every county on the U.S. freight network, using
public federal data: FRA accident (Form 54) and crossing-inventory (Form 71) records, the BTS North
American Rail Network, and NOAA nClimGrid-Daily county temperatures.

> Status: release in preparation. Quick start, the outputs-to-paper map, "How to price your own
> rule", limitations and citation details are being completed.

## Layout

```
config.yaml                 inputs and relative paths (copy config.local.example.yaml to override raw_dir)
data/README.md              every data source, version, size and terms
data/download_data.py       fetches the raw federal data into data/raw/ (git-ignored)
data/derived/               small committed tables (exposure layer, per-county delay, summaries)
notebooks/01_incident_analysis.ipynb    Form 54 cleaning, cause codes, Fig. 1
notebooks/02_traffic_proxy.ipynb        Form 71 county exposure layer (N_c, S_o) and NARN route-miles (L_c)
notebooks/03_owner_route_miles.ipynb    route-miles by county and first-listed owner (check against data/derived)
notebooks/04_heat_delay_model.ipynb     delay model, Table I, Fig. 2, owner-assigned pricing, sweeps, validation
src/raildelay/              config loader
outputs/                    everything the notebooks write (git-ignored)
environment.yml, requirements.txt       the environment the results were produced in
```

Run the notebooks in order (01 → 04) from the `notebooks/` folder. Each reads only `data/` and the
outputs of earlier notebooks.

## AI assistance

Parts of the code were generated with Anthropic's Claude; all of it was reviewed and verified by the
first author.

## Contact

Liam Reeves, liam.reeves01@utrgv.edu

## License

Code: MIT (see `LICENSE`). Data: U.S. federal public data under its sources' terms (see `data/README.md`).
