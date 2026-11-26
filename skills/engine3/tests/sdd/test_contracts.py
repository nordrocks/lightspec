"""Контракты SDD проверяются вместе с актуальным каталогом и профилем."""

import unittest

from skills.engine3.core.models.common.builtins import Stage
from skills.engine3.tests.support import A, H, X, P, T, R
from skills.engine3.tests.sdd.support import SddWorkspaceCase


class ContractIntegrationTests(SddWorkspaceCase):
    def test_contract_variants_resolve_model_references_and_require_their_sections(self):
        self.put("specs/archive/base/spec.md", self.spec(Stage.CLOSED, identifier=A))
        contract = f'''# API {{type=contract, id="{H}"}}
Source: [Base](ref:{A})

Public interface.

## Read {{id="{X}"}}
Source: [Base](ref:{A})
Type: operation
Input: [Payload](ref:{R})
Output: [Payload](ref:{R})
Errors: [Payload](ref:{R})

Read a payload.

## Changed {{id="{P}"}}
Source: [Base](ref:{A})
Type: event
Content: [Payload](ref:{R})

Announce a payload.

## Exchange {{id="{T}"}}
Source: [Base](ref:{A})
Type: protocol

Exchange payloads.

### Шаги

Send and receive.

## Payload {{id="{R}"}}
Source: [Base](ref:{A})
Type: model

Payload data.

### Поля

Field definition.
'''
        path = "specs/main/api.md"
        self.put(path, contract.encode())
        self.good(self.operations.validate_workspace(), "ready")
        for section in ("### Шаги\n\nSend and receive.\n", "### Поля\n\nField definition.\n"):
            with self.subTest(section=section.splitlines()[0]):
                self.put(path, contract.replace(section, "").encode())
                self.bad(self.operations.validate_workspace(), "doc.part_count")


if __name__ == "__main__":
    unittest.main()
