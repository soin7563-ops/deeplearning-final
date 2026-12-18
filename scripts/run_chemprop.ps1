# Chemprop 2.3 D-MPNN 활성 예측 모델 학습·평가
#
# LightGBM 기준선과 완전히 같은 골격 분할(data/ca2_chemprop.csv의 split 열)을 쓴다.
# 두 모델이 같은 자료를 보게 해야 비교가 성립한다.
#
# GPU가 없으므로 accelerator는 cpu로 고정한다.

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$py   = "C:\Users\csb75\anaconda3\envs\vsgnn\python.exe"
$cp   = "C:\Users\csb75\anaconda3\envs\vsgnn\Scripts\chemprop.exe"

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
