import argparse
import json
from pathlib import Path
from typing import Any

from training.dataset import SURICATA_COMPATIBLE_FEATURES


SURICATA_MAPPING = {
    "Destination Port": ["dest_port", "flow.dest_port"],
    "Flow Duration": ["flow.age", "flow.start", "flow.end", "timestamp"],
    "Total Fwd Packets": ["flow.pkts_toserver"],
    "Total Backward Packets": ["flow.pkts_toclient"],
    "Total Length of Fwd Packets": ["flow.bytes_toserver"],
    "Total Length of Bwd Packets": ["flow.bytes_toclient"],
    "Flow Bytes/s": ["derived:directional_bytes/duration"],
    "Flow Packets/s": ["derived:directional_packets/duration"],
    "Down/Up Ratio": ["derived:pkts_toclient/pkts_toserver"],
    "Average Packet Size": ["derived:total_bytes/total_packets"],
    "Avg Fwd Segment Size": ["derived:bytes_toserver/pkts_toserver"],
    "Avg Bwd Segment Size": ["derived:bytes_toclient/pkts_toclient"],
}


def compatibility_report(manifest_path: Path) -> dict[str, Any]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    full_features = manifest["feature_names"]
    return {
        "clean_dataset_manifest": str(manifest_path),
        "ordinary_wazuh_alert": {
            "compatible": False,
            "available_model_features": [],
            "missing_feature_count": len(full_features),
            "reason": (
                "The normalized Wazuh alert schema contains rule/agent/log fields, not "
                "CICFlowMeter packet and flow statistics"
            ),
            "recommendation": "Train a separate alert-native model from labeled Wazuh alert JSON",
        },
        "cicids_full_profile": {
            "compatible": False,
            "feature_count": len(full_features),
            "reason": "Most IAT, TCP flag, active/idle and window features are absent from Wazuh alerts",
        },
        "suricata_eve_flow_via_wazuh": {
            "compatible": True,
            "conditional": True,
            "feature_count": len(SURICATA_COMPATIBLE_FEATURES),
            "features": SURICATA_COMPATIBLE_FEATURES,
            "mapping": SURICATA_MAPPING,
            "requirements": [
                "Suricata EVE flow output is enabled",
                "Wazuh agent collects eve.json or the live adapter reads it directly",
                "External validation is performed because byte semantics differ from CICFlowMeter",
            ],
        },
        "decision": {
            "training_profile": "suricata",
            "offline_only_profile": "full",
            "api_endpoint": "/analyze/suricata-flow",
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit model feature compatibility with Wazuh inputs")
    parser.add_argument(
        "--manifest", type=Path, default=Path("data/clean/cicids2017/manifest.json")
    )
    parser.add_argument(
        "--output", type=Path, default=Path("reports/wazuh_feature_compatibility.json")
    )
    args = parser.parse_args()
    report = compatibility_report(args.manifest)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
