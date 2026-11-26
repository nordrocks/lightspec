{type=contract}

element-kind: enum(operation, event, protocol, model)

# <text> {label=Header, identifiable, count=1, body=required}
Source: ref(spec) {count=1}

## <text> {label=Element, identifiable, count=1..*, body=required}
Source: ref(spec) {count=1}
Type: element-kind {count=1}
Input: list(ref(contract.Element)) {count=0..1, when=Type:operation}
Implements: list(ref(requirements.Requirement, contract.Element)) {count=0..1}
Kind: contract.element-kind {count=0..1}

### Fields {label=Fields, count=1, body=required, when=Type:model}

### Guarantees {label=Guarantees, count=0..1, body=required, when=Type:operation|event}
