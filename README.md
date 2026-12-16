# Alysa’s HPLC Analyzer

**Version 2.2 · Windows x64 · English / 简体中文**

Review paired HPLC–UV traces and peak tables from Clarity on a local Windows computer. Select an injection to see the chromatogram, the values reported by Clarity, and the peak shape measurements calculated by Alysa.

This repository contains the desktop application and a generic configuration template. It starts with an empty batch. No instrument exports, laboratory archives or Python packages are bundled.

## Quick start

Install 64-bit Python 3.14 with Tcl/Tk and the Python launcher. Download and extract this repository to a writable folder. Open PowerShell in the folder containing `app.py` and run

```powershell
py -3.14 -m pip install --target .deps -r requirements.txt
py -3.14 app.py
```

For later launches, double-click **Start.cmd**. The public build starts in English. Use **中文** or **English** at the top right to switch languages. The selection is stored locally in `.alysa-language`. Original sample names, notes and review history retain their original text.

## Review a batch

1. Choose **New import** for a separate experiment. Select files, a directory, ZIP or RAR. Use **Append files** or **Append folder** for additional exports from the same experiment. RAR support depends on Windows `tar.exe`. If it fails, extract with 7-Zip and import the folder.
2. Check the experiment record. Verify the compound, dates, analyst and method. Choose **Archive** to create a local record, or **Not now** to review first.
3. Open **Settings & notes**. Replace the illustrative method windows, gradients and signal threshold before interpreting results. Map method file names to N or O. Gradients document the experiment and do not control an instrument.
4. Check **Issues** for unmatched files, conflicting versions and signal flags. In **Peak review**, inspect overlays, choose a peak and record your decision. Enter a reason when excluding a run.
5. Use **Peak shape** to inspect the baseline and height crossings. Use **Calibration & residuals** for a selected group and injection volume. Keep multiple concentrations in the filter.
6. **Export CSV** uses the filtered rows. **Save PNG** writes the displayed plot. **Save** preserves the batch and review history.

## Supported inputs

The parser targets a specific tab-delimited Clarity text export layout. Check a representative pair before importing a large directory.

| Export | Expected fields |
| --- | --- |
| UV trace | `Data Original` and two numeric columns headed `[Min.]` and `[mAU]` |
| Peak table | First heading `Peak No.`, plus `Reten. Time [min]`, `Area [mAU.s]`, `Height [mAU]`, `W05 [min]` and a `Primary file` entry |

The trace's original file stem must match the peak table's primary file. A fictional example is `NN-X8-12_01_15_2025 2_30_00 PM_001`. The suffix gives month, day, year, time and injection number. Native instrument binaries and arbitrary column layouts are unsupported.

The example name `NN-X8-12` encodes group NN, concentration 8 µg/mL and volume 12 µL. The two letters indicate sample state and method, respectively (N for new, O for old). The four supported groups are NN, NO, ON and OO. The configurable regular expression captures group, concentration, blank type and volume, in that order. A plan CSV uses a first column named `name`, with one injection name per row.

## Reading the results

| Source | Values |
| --- | --- |
| Blue · Clarity | Retention time, integrated area, height and W05 (full width at half maximum) |
| Green · Alysa | Width at 5%, tailing factor, asymmetry, theoretical plates and resolution to the closest integrated peak |

Alysa estimates the UV baseline from the outer 5% of samples at each end of a window spanning RT ± 2 × W05. It interpolates height crossings after baseline subtraction. Tailing uses 5% height and asymmetry uses 10%. W50 is an independent UV estimate of half-height width. The reported area always comes from Clarity.

Plate count uses 5.54 × (RT / W05)². Resolution uses 1.18 × the absolute retention-time difference divided by the sum of the two half-height widths. Verify the identity of the neighboring peak before comparing resolution across runs.

Calibration uses unweighted least squares with an intercept and requires at least two distinct concentrations. Missing and excluded measurements never become zero-area observations. A dash indicates an unavailable value. Use **Details** to investigate.

These calculations support exploratory review. Check integrations and peak assignments against the original instrument records before drawing conclusions.

## Local storage and privacy

The **Library** stores independent `.alysa` archives beside the application. Each archive contains original export bytes, metadata, configuration and review history. Save changes before selecting **Back up all**. Use **Merge backup** on another installation to restore saved records.

Keep experiment files, backups, CSV reports and screenshots outside the public repository. They can contain analyst names, local paths and unpublished results. Use trusted input files and inspect filenames before uploading anything to GitHub.

