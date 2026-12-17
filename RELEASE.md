# 社員向けカタログの公開手順

## 統合範囲

- 基点は main の b392979 と開発版の 77e39ae。main 固有のデータ更新4件を含む627件を保持した。自動公開停止を維持し、同期ジョブから書き込み・公開経路を削除した。
- 旧プレビュー導入と固定候補更新の3件は廃止した。統合前の main には旧手動処理が残るため「Publish approved development preview」を実行しない。
- 組織の想定公開先は https://po-tamura.github.io/catalog-search/ 。Pages の設定変更や公開は別途承認が必要。

## 公開前の確認（公開操作なし）

1. catalog-release-candidate の対象コミットと、main が基点から進んでいないことを確認する。差分があれば再レビューする。
2. GitHub Actions の Catalog development sync を候補ブランチで手動実行する。audit_candidate を true、apply を false にする。既定ブランチのフォームに項目がない場合、既存の権限がある端末で次を実行する。

   ```sh
   gh workflow run catalog-dev-sync.yml -R po-tamura/catalog-search --ref catalog-release-candidate -f audit_candidate=true -f apply=false
   ```

3. Audit candidate in temporary storage がスキップされず成功したことを確認する。595件、review_required が0、SHA256 が下記と一致し、Chromium と WebKit で dev と live の計4結果が必要。legacy_accepted は既存の許可リストに含まれる公開可否空欄の件数なので確認する。実行環境の一時コピーで昇格を予行し、候補ファイルは保存しない。

   `f26e8176bdbc8e732ae5eaca2247a01daea41e7a727e4918a3c845dcac775cae`（Actions #88）

4. 件数、指紋、監査、画面のいずれかが不一致なら停止する。指紋の自動更新は禁止。ハッシュから元データは復元できない。

## データ反映の承認後

既存の読み取り用接続、Python 3.12、Node.js、Playwright 1.56.1 と両ブラウザが使える管理端末で、作業ツリーがクリーンな候補ブランチを使用する。認証値をコマンドやログに記載しない。GitHub Actions での反映は次節の専用ジョブに限る。ローカルの --stage-release は Actions から実行できない。

```sh
SYNC_WRITE=0 CATALOG_WRITE_MODE=preview CATALOG_COMPANY_SEARCH=1 \
CATALOG_COMPANY_GROUPS=1 CATALOG_TITLE_PREVIEW=1 CATALOG_CANDIDATE_UI=1 \
python3 -B scripts/validate_candidate.py --stage-release
python3 -B scripts/release_gate.py
python3 -B -m unittest discover -s scripts
node scripts/test_search_ui.cjs dev
node scripts/test_search_ui.cjs live
node scripts/test_browser.cjs
git status --short
```

SYNC_WRITE=0 は同期処理による直接書き込みを止める。明示した --stage-release のみが監査・ブラウザ試験・予行を経て dev/catalogs.js、live/catalogs.js、scripts/retired_catalog_ids.json の3ファイルを作業ツリーに反映する。Git のステージングや送信は行わない。3ファイルを一括でレビューし候補ブランチにコミットする。再度手動監査を行う。旧同期スクリプトの書き込みモードは使用しない。

## 限定例外　候補ブランチへの手動反映

**ChatGPT のレビュー完了と正式反映の承認後に限り**、以下の経路を利用できる。ローカル反映と併用しない。既定ブランチに登録済みの catalog-dev-sync.yml を候補ブランチの ref で呼ぶ。候補ブランチの同一コミットにある catalog-promote.yml は workflow_call 専用で、単独起動もスケジュール起動もできない。既定ブランチの変更は不要。

レビュー対象の候補ブランチ先頭の40桁の Git コミット ID を REVIEWED_SHA に手動で指定する。データ SHA256 とは別の値であり、実行時の最新値で自動補完しない。既存の権限を持つ管理端末で、承認後に以下を1回だけ実行する。

```sh
gh workflow run catalog-dev-sync.yml -R po-tamura/catalog-search \
  --ref catalog-release-candidate -f promote_sha="${REVIEWED_SHA:?reviewed commit required}" \
  -f audit_candidate=false -f apply=false
```

- promote_sha が空の通常同期・監査は引き続き読み取り専用。apply は書き込みを有効にしない。専用ジョブだけが contents: write を要求する。既存の権限で拒否された場合は停止し、権限を変更しない。
- 起動時に対象リポジトリ、呼び出し元、手動イベント、ref、レビュー済み SHA、チェックアウト、リモート先頭を照合。既存の Notion 接続は読み取りに限る。595件、固定 SHA256、監査要確認0件、両ブラウザと両アプリの検証、予行をすべて必須とする。
- 一時コピーで上記3ファイルだけを反映し、公開検査・全回帰テスト・両検索 UI・両ブラウザ試験を再実行する。候補データをログや成果物に残さない。テスト済みツリーと親コミットを照合し、push 直前に再度 ref と先頭 SHA を確認する。更新はその SHA の直系の子1件のみ。競合したら上書きせず、新しい SHA を再レビューする。
- 成功時は Verified candidate commit の SHA とリモート先頭、変更3ファイルを照合し、前述の audit_candidate=true で再監査する。通信障害時は再試行前にリモートを確認する。公開・main への統合はこの手順に含まれない。

## 公開と切り戻し（別途承認後のみ）

1. 公開前の正常な配信物と対応する Git SHA、Pages 設定、公開先を記録し、復旧可能なことを確認する。現行627件をそのまま再公開できるとは限らない。除外済み資料や権限の再確認が必要。
2. 承認後にレビュー済み PR で main へ統合する。自動公開は停止したまま、対象 SHA を確認して Catalog Pages deployment を main から手動実行する。リリース検査と組織 URL が一致しなければ停止する。
3. 公開先のトップ、live、dev を新規ブラウザと既存端末で確認する。両アプリの登録595件、検索、取扱元表示、旧版切り替え、キャッシュ更新を確認する。
4. 公開前の中止は候補ブランチを保留し、必要ならデータ反映コミットだけを revert する。公開後の障害は以後の公開を停止し、直前の承認済み配信物と差分を確認する。復旧用ブランチで対象変更を revert し、データと台帳の整合性を保つ。旧公開処理を復活させない。旧データが必要なら復旧対象の掲載可否と件数・指紋を別途再承認し、検査を維持した復旧 PR で再試験する。承認後に手動再配信し同じ確認を繰り返す。main の強制更新は禁止。
