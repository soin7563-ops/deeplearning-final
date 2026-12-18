# Chemprop 2.3 D-MPNN 활성 예측 모델 학습·평가
#
# LightGBM 기준선과 완전히 같은 골격 분할(data/ca2_chemprop.csv의 split 열)을 쓴다.
# 두 모델이 같은 자료를 보게 해야 비교가 성립한다.
#
# GPU가 없으므로 accelerator는 cpu로 고정한다.

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
# 경로를 박아 두면 다른 PC에서 못 쓴다. 환경 변수로 지정할 수 있게 하고,
# 없으면 PATH에서 찾는다. Chemprop은 RDKit 버전 충돌 때문에 별도 환경에 있다.
$py = if ($env:VSGNN_PYTHON) { $env:VSGNN_PYTHON } else { (Get-Command python).Source }
$cp = if ($env:CHEMPROP_EXE) { $env:CHEMPROP_EXE } else { (Get-Command chemprop).Source }
if (-not $cp) { throw "chemprop을 찾지 못했다. CHEMPROP_EXE 환경 변수로 지정해라." }
Write-Output "python : $py"
Write-Output "chemprop: $cp"

& $py -I (Join-Path $PSScriptRoot 'prep_chemprop_input.py')

$data = Join-Path $root 'data\ca2_chemprop.csv'
$out  = Join-Path $root 'models\chemprop'
New-Item -ItemType Directory -Force $out | Out-Null

Write-Output "=== Chemprop 학습 시작 $(Get-Date -Format 'HH:mm:ss') ==="
& $cp train `
    --data-path $data `
    --output-dir $out `
    --task-type regression `
    --smiles-columns smiles `
    --target-columns pchembl `
    --splits-column split `
    --epochs 60 `
    --patience 15 `
    --batch-size 64 `
    --message-hidden-dim 300 `
    --depth 4 `
    --ffn-num-layers 2 `
    --dropout 0.1 `
    --metrics mae rmse r2 `
    --accelerator cpu `
    --num-workers 0 `
    --pytorch-seed 13 `
    --ensemble-size 1
Write-Output "=== 학습 종료 $(Get-Date -Format 'HH:mm:ss') ==="

Get-ChildItem -Recurse $out -Filter "*.pt" | Select-Object FullName, Length
