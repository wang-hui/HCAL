# DLPHIN: Deep Learning Processes for HCAL INtegration

The setup works for Run 3. Please use branch Run2_UL for Run 2.

```
cmsrel CMSSW_16_1_3
cd CMSSW_16_1_3/src
cmsenv
git cms-addpkg RecoLocalCalo/HcalRecProducers
git cms-addpkg RecoLocalCalo/HcalRecAlgos
git clone https://github.com/wang-hui/HCAL.git
cd HCAL
python DLPHIN_setup.py cp #this script copies the modified / added files as listed below
cd ..
scram b -j 4
```

Modified files:
```
RecoLocalCalo/HcalRecAlgos/BuildFile.xml
RecoLocalCalo/HcalRecProducers/python/HBHEPhase1Reconstructor_cfi.py
RecoLocalCalo/HcalRecProducers/src/HBHEPhase1Reconstructor.cc
```

Added files:
```
RecoLocalCalo/HcalRecAlgos/interface/DLPHIN.h
RecoLocalCalo/HcalRecAlgos/src/DLPHIN.cc
RecoLocalCalo/HcalRecProducers/python/DLPHIN_cfi.py
```

Plot charge distribution in 8 time samples
```
cd HCAL
cmsRun analyze_data_RAW2DIGI_RECO.py
python3 plot_net_charge.py TTreeRun2026B_JetMET0_RAW_run_401868.root
```
