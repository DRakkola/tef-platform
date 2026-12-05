# TEF image generation on Cloudflare

This Worker adapts the bearer-authenticated `POST /` contract from [free-image-generation-api](https://github.com/saurav-z/free-image-generation-api/tree/3d20626cc458077ca1177ed34638c9cac05590d4). It uses the Workers AI binding and [FLUX.1 Schnell](https://developers.cloudflare.com/workers-ai/models/flux-1-schnell/) to return a JPEG for one prompt per request. Cloudflare meters inference in [neurons](https://developers.cloudflare.com/workers-ai/platform/pricing/).

## Deploy

Run these commands from this directory with Node 24.22.0 or later in the 24.x line. If `.env.worker` is already present, keep the existing key.

```sh
npm ci
npm test
npm run build
npx cf auth login
(umask 077; set -C; openssl rand -hex 32 | sed 's/^/API_KEY=/' > .env.worker)
npm run deploy -- --secrets-file .env.worker
```

In the ignored `.env.local` file, set `IMAGE_GENERATION_URL` to the HTTPS Worker URL reported by the deploy command. The generation command reads its bearer key from the ignored `.env.worker` file. Keep both files on the operator's machine. Give the key only to trusted callers that should be able to spend the account's inference quota.

## Generate an option image

Save the illustration prompt in a UTF-8 text file or use the prepared prompt for the question and choice in the private listening-bank files. Run the command with a new output filename.

```sh
npm run generate -- prompt.txt s01-q01-a.jpg
```

Review the image and upload it to the matching choice in the question editor. Enter French alternative text that describes the image and save the draft. Use the app's existing private Supabase storage configuration for the upload. The Worker only generates the JPEG and does not persist question data or files.

The Worker expects `Authorization: Bearer <API_KEY>` and a JSON body with a `prompt` of 1 to 2,048 characters. Successful responses have content type `image/jpeg`. Allow one minute for the generation command.
