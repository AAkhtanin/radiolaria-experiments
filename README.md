# Radiolaria experiments

This repository collects reproducible engineering experiments on pinned revisions of [Radiolaria OS](https://github.com/AAkhtanin/hedgehog-os). Each report identifies the source revision, gives the steps to reproduce the experiment, and explains what was observed.

## First experiment

Two licence offers have the same price but different terms. In a mock €100 payment, when can the buyer tell which offer Purchasing approved, and what happens if the evidence changes before dispatch? [S8 · Which offer did Purchasing approve?](experiments/s8-offer-approval/Radiolaria_S8_offer_evidence.md)

## P4 · Can a reader tell whether the gate stopped a changed destination?

Two mock orders produced opposite gate decisions. Removing the gate span left identical OTLP/JSON exports. [Read the P4 experiment and check the nine saved traces](experiments/p4-approval-binding/README.md) with the Python standard library.

## Order Recovery · The service is back. What happened to my order?

The bank and kitchen both commit, lose their replies and restart with new keys. Can the customer recover the original receipts? [Try swapping two same-price orders, inspect the signed evidence or run a fresh pair on a Mac](experiments/order-recovery/README.md).

## Order Recovery II · A replacement Pod answered. Did the customer have a ticket?

[Run the Radiolaria Green and Azure KARS experiment](experiments/order-recovery-kars/README.md). Follow one order across a failed reply and a Kubernetes recovery. Verify the saved evidence offline, then exchange two genuine replies for the very same order and check which request each one answers.
