#!/usr/bin/env python3

import argparse
from array import array
from pathlib import Path
import ROOT

TREE_NAME = "DLPHIN_analyzer/DLPHINTree"
SAMPLE_COUNT = 8
MIN_TOTAL_CHARGE_FC = {"HB": 5000, "HE": 5000}
FRACTION_BINS = 500
FRACTION_RANGE = (-2.0, 3.0)


def book_distributions(dataframe):
    """Book the heatmaps and channel-weighted means on the same event loop."""
    declared = ROOT.gInterpreter.Declare(
        r"""
        namespace MyCharge {
        struct PulseFractions {
            std::array<ROOT::VecOps::RVec<int>, 2> samples;
            std::array<ROOT::VecOps::RVec<double>, 2> fractions;
        };

        template <typename Charges, typename Pedestals, typename Subdetectors>
        PulseFractions channelFractions(const Charges& raw,
                                       const Pedestals& pedestals,
                                       const Subdetectors& subdetectors,
                                       const std::array<double, 2>& minTotal) {
            if (raw.size() != pedestals.size() || raw.size() != subdetectors.size())
                throw std::runtime_error("Mismatched channel counts in DLPHINTree");

            PulseFractions result;
            for (std::size_t channel = 0; channel < raw.size(); ++channel) {
                std::array<double, 8> net;
                if (raw[channel].size() != net.size() || pedestals[channel].size() != net.size())
                    throw std::runtime_error("Each channel must have eight time samples");

                const int subdet = subdetectors[channel];
                if (subdet != 1 && subdet != 2)
                    throw std::runtime_error("Expected HCAL subdetector ID 1 (HB) or 2 (HE)");

                double total = 0.;
                for (std::size_t ts = 0; ts < net.size(); ++ts) {
                    net[ts] = static_cast<double>(raw[channel][ts]) - pedestals[channel][ts];
                    total += net[ts];
                }
                if (!std::isfinite(total))
                    throw std::runtime_error("Non-finite total net charge in DLPHINTree");
                if (total <= minTotal[subdet - 1])
                    continue;

                auto& samples = result.samples[subdet - 1];
                auto& fractions = result.fractions[subdet - 1];
                for (std::size_t ts = 0; ts < net.size(); ++ts) {
                    samples.push_back(static_cast<int>(ts));
                    fractions.push_back(net[ts] / total);
                }
            }
            return result;
        }
        }
        """
    )
    if not declared:
        raise RuntimeError("ROOT could not compile the net-charge helper")

    pulses = dataframe.Define(
        "MyPulses",
        "MyCharge::channelFractions(RawChargesVec, PedestalsVec, SubdetVec, "
        f"{{{MIN_TOTAL_CHARGE_FC['HB']}, {MIN_TOTAL_CHARGE_FC['HE']}}})",
    )
    distributions = {}
    for index, name in enumerate(MIN_TOTAL_CHARGE_FC):
        sample_column = f"{name}TimeSample"
        fraction_column = f"{name}NetChargeFraction"
        subdetector = pulses.Define(
            sample_column, f"MyPulses.samples[{index}]"
        ).Define(fraction_column, f"MyPulses.fractions[{index}]")
        profile_model = ROOT.RDF.TProfile1DModel(
            f"mean_{name}", "", SAMPLE_COUNT, -0.5, SAMPLE_COUNT - 0.5
        )
        hist_model = ROOT.RDF.TH2DModel(
            f"fractions_{name}", ";Time sample;Net-charge fraction;Channel pulses / bin",
            SAMPLE_COUNT, -0.5, SAMPLE_COUNT - 0.5, FRACTION_BINS, *FRACTION_RANGE,
        )
        distributions[name] = (
            subdetector.Histo2D(hist_model, sample_column, fraction_column),
            subdetector.Profile1D(profile_model, sample_column, fraction_column),
        )
    return distributions


def draw_distributions(distributions, output):
    ROOT.gStyle.SetOptStat(0)
    ROOT.gStyle.SetPalette(ROOT.kViridis)
    canvas = ROOT.TCanvas("net_charge", "HCAL net-charge fractions", 1380, 690)
    canvas.Divide(2, 1)

    panels = []
    occupied_y_bins = set()
    max_count = 1.0
    for name, (hist_result, profile_result) in distributions.items():
        hist, profile = hist_result.GetValue(), profile_result.GetValue()
        count = int(profile.GetBinEntries(1))
        panels.append((name, hist, profile, count))
        print(f"{name}: {count:,} channel pulses passed")
        if not count:
            continue
        means = [profile.GetBinContent(ts + 1) for ts in range(SAMPLE_COUNT)]
        print(f"TS 0-7: {', '.join(f'{value:.6f}' for value in means)}")
        in_range = hist.Integral()
        if in_range != count * SAMPLE_COUNT:
            raise RuntimeError(
                f"{name}: {int(count * SAMPLE_COUNT - in_range)} fractions outside "
                f"the histogram range {FRACTION_RANGE}"
            )
        max_count = max(max_count, hist.GetMaximum())
        for y_bin in range(1, FRACTION_BINS + 1):
            if hist.Integral(1, SAMPLE_COUNT, y_bin, y_bin) > 0:
                occupied_y_bins.add(y_bin)

    if not occupied_y_bins:
        raise SystemExit("No HB or HE channels pass the total net-charge cut")

    first_y = max(1, min(occupied_y_bins) - 4)
    last_y = min(FRACTION_BINS, max(occupied_y_bins) + 4)
    samples = array("d", range(SAMPLE_COUNT))
    graphs = [] #keep graphs alive in for loop
    legends = []
    for index, (name, hist, profile, count) in enumerate(panels, start=1):
        pad = canvas.cd(index)
        pad.SetLeftMargin(0.14)
        pad.SetRightMargin(0.18)
        pad.SetBottomMargin(0.12)
        #pad.SetTopMargin(0.15)
        pad.SetLogz()
        hist.GetYaxis().SetRange(first_y, last_y)
        hist.GetYaxis().SetTitleOffset(1.45)
        hist.GetZaxis().SetTitleOffset(1.45)
        hist.GetZaxis().SetMaxDigits(4)
        hist.SetTitle(f"{name} #Sigma net charge > {MIN_TOTAL_CHARGE_FC[name]:,.0f} fC ({count:,} channels)")
        for ts in range(SAMPLE_COUNT):
            hist.GetXaxis().SetBinLabel(ts + 1, str(ts))
        hist.SetMinimum(1.0)
        hist.SetMaximum(1.1 * max_count)
        hist.Draw("COLZ")

        if count:
            means = array("d", (profile.GetBinContent(ts + 1) for ts in range(SAMPLE_COUNT)))
            mean = ROOT.TGraph(SAMPLE_COUNT, samples, means)
            mean.SetLineColor(ROOT.kRed)
            mean.SetLineWidth(2)
            mean.SetMarkerStyle(20)
            mean.SetMarkerSize(0.8)
            mean.Draw("LP SAME")
            graphs.append(mean)

            legend = ROOT.TLegend(0.2, 0.8, 0.6, 0.9)
            legend.SetBorderSize(0)
            legend.SetFillStyle(0)
            legend.SetTextSize(0.032)
            legend.AddEntry(mean, "Mean fraction", "lp")
            legend.Draw()
            legends.append(legend)

    canvas.SaveAs(str(output))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="Local ROOT file or XRootD URL")
    parser.add_argument("-o", "--output", type=Path, default=Path("net_charge_hist2d.png"))
    parser.add_argument("--threads", type=int, default=4)
    args = parser.parse_args()
    if args.threads < 1:
        parser.error("--threads must be at least 1")

    ROOT.gROOT.SetBatch(True)
    if args.threads > 1:
        ROOT.EnableImplicitMT(args.threads)
    dataframe = ROOT.RDataFrame(TREE_NAME, args.input)
    #dataframe = dataframe.Range(1000)
    draw_distributions(book_distributions(dataframe), args.output)


if __name__ == "__main__":
    main()
