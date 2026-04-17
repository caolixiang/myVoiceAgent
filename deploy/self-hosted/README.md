# Self-Hosted LiveKit + SIP

This folder contains the minimal infra-first setup for a single VPS:

- `redis`
- `livekit-server`
- `livekit-sip`

It does not include the agent container. The agent can be deployed later and only needs outbound connectivity to LiveKit and the model provider.

For this repo, the preferred self-hosted telephony path is now:

- `Callcentric` DID and SIP account
- `Callcentric` DID Forward or Call Treatments
- your VPS `livekit-sip`
- LiveKit inbound trunk + dispatch rule
- your deployed agent

The older `Twilio Voice webhook / TwiML Bin -> LiveKit SIP` path is still kept in this folder as an inbound-only alternative.

## Example Values

Replace the example values in this guide with your own server and SIP details:

- Public IP: `203.0.113.10`
- LiveKit HTTP/WebSocket endpoint: `ws://203.0.113.10:7880`
- SIP signaling: `203.0.113.10:5060`
- API key: `devkey`

The real API secret should not be stored in this repo. Keep it on the VPS in:

- `/root/livekit-stack/.env`

## Files

- `.env.example`: infra env for the VPS stack
- `.deploy.local.example`: local-only deploy target settings for the helper script
- `docker-compose.yml`: Redis + LiveKit + SIP
- `agent.env.example`: env values for an agent that connects to this self-hosted stack
- `inbound-trunk.callcentric.example.json`: inbound trunk template for a Callcentric DID forwarded to your LiveKit SIP endpoint
- `outbound-trunk.callcentric.example.json`: outbound trunk template that registers LiveKit against Callcentric
- `outbound-participant.callcentric.example.json`: example outbound call payload for `lk sip participant create`
- `dispatch-rule.my-agent.example.json`: dispatch rule template that sends each caller to a unique room and dispatches `my-agent`
- `inbound-trunk.any-number.example.json`: legacy TwiML-authenticated inbound trunk template
- `twiml-bin.livekit.example.xml`: legacy TwiML Bin body for `Twilio -> LiveKit SIP`

## Bring Up The Stack

On the VPS:

```bash
mkdir -p /root/livekit-stack/data/redis
cd /root/livekit-stack
cp /path/to/this/repo/deploy/self-hosted/.env.example .env
cp /path/to/this/repo/deploy/self-hosted/docker-compose.yml docker-compose.yml
docker compose up -d
```

## Verify

```bash
cd /root/livekit-stack
docker compose ps
docker compose logs --tail=100 livekit sip
ss -lntup | egrep ':(7880|7881|5060|6379)\b'
```

From your local machine:

```bash
curl -I http://203.0.113.10:7880
lk --url http://203.0.113.10:7880 --api-key devkey --api-secret '<secret>' room list
```

## Required Ports

You still need the cloud provider security group to allow:

- `7880/tcp`
- `7881/tcp`
- `5060/tcp`
- `5060/udp`
- `10000-20000/udp`
- `50000-60000/udp`

## Callcentric Inbound

LiveKit's official SIP workflow for third-party providers is:

1. create an inbound trunk
2. create a dispatch rule
3. let the dispatch rule place the SIP caller and your agent into a room

For Callcentric, the cleanest inbound setup is:

1. Buy a DID in Callcentric.
2. Forward that DID to your LiveKit SIP endpoint as a SIP URI, for example:

```text
sip:+12025550123@203.0.113.10:5060
```

3. Create the LiveKit inbound trunk using your DID and, optionally, an IP allowlist.
4. Create a dispatch rule that sends each inbound call to `my-agent`.

### 1. Callcentric-side forwarding

Callcentric's public docs say:

- DID Forward can send calls to a SIP URI or IP address
- DID Forward takes priority over Call Treatments when both are configured

So pick one approach and keep it simple:

- preferred: DID Forward directly to the SIP URI above
- alternative: Call Treatments that route the DID to the same SIP URI

Using the DID in the SIP URI keeps the called number explicit, which matches LiveKit's `numbers`-based inbound trunk flow cleanly.

### 2. Create the inbound trunk

Edit [inbound-trunk.callcentric.example.json](/Users/caolixiang/code/grok/deploy/self-hosted/inbound-trunk.callcentric.example.json) and then create it:

```bash
lk --url http://203.0.113.10:7880 --api-key devkey --api-secret '<secret>' \
  sip inbound create deploy/self-hosted/inbound-trunk.callcentric.example.json
```

The example file includes:

- your DID in `numbers`
- `allowedAddresses` with the Callcentric public network ranges from their firewall FAQ

If you want to debug first and harden second, you can temporarily remove `allowedAddresses`, confirm the call path works, then add back the actual source IPs or CIDR blocks you observe.

### 3. Create the dispatch rule

Edit the trunk ID in [dispatch-rule.my-agent.example.json](/Users/caolixiang/code/grok/deploy/self-hosted/dispatch-rule.my-agent.example.json), then create it:

```bash
lk --url http://203.0.113.10:7880 --api-key devkey --api-secret '<secret>' \
  sip dispatch create deploy/self-hosted/dispatch-rule.my-agent.example.json
```

Important:

- `agentName` must match the agent name registered in your code
- in this repo, the current agent name is `my-agent`

### 4. Expected inbound call path

When inbound is working, the sequence should be:

1. the caller dials your Callcentric DID
2. Callcentric forwards the DID to `203.0.113.10:5060`
3. `livekit-sip` matches the inbound trunk
4. LiveKit matches the dispatch rule
5. a room like `call-...` is created
6. `my-agent` is dispatched into that room
7. the agent speaks first

## Callcentric Outbound

LiveKit outbound calling uses:

1. an outbound trunk
2. a SIP participant create request

### 1. Callcentric account details

Callcentric's generic SIP setup page documents:

- SIP server / outbound proxy / domain: `sip.callcentric.net`
- port: `5060`
- username: your `1777...` Callcentric account or extension
- password: your Callcentric SIP password

If you are using the default `Ext 100`, Callcentric says you can register with just the base `1777...` account ID. You do not need to append `100`.

Edit [outbound-trunk.callcentric.example.json](/Users/caolixiang/code/grok/deploy/self-hosted/outbound-trunk.callcentric.example.json) with:

- your purchased outbound caller ID number in `numbers`
- your `1777...` username in `authUsername`
- your SIP password in `authPassword`

Then create it:

```bash
lk --url http://203.0.113.10:7880 --api-key devkey --api-secret '<secret>' \
  sip outbound create deploy/self-hosted/outbound-trunk.callcentric.example.json
```

Copy the returned trunk ID.

### 2. Place a test outbound call

Edit [outbound-participant.callcentric.example.json](/Users/caolixiang/code/grok/deploy/self-hosted/outbound-participant.callcentric.example.json) with:

- the outbound trunk ID from the previous step
- the destination number in the format Callcentric expects

Then place the call:

```bash
lk --url http://203.0.113.10:7880 --api-key devkey --api-secret '<secret>' \
  sip participant create deploy/self-hosted/outbound-participant.callcentric.example.json
```

Callcentric's own dialing rules matter here:

- US / Canada: use `1` + area code + number, for example `12135551234`
- international: use `011` + country code + number

Do not assume `+E.164` formatting for `sip_call_to` on Callcentric.

### 3. Expected outbound call path

When outbound is working, the sequence should be:

1. your agent or CLI creates a SIP participant
2. LiveKit uses the Callcentric outbound trunk
3. Callcentric places the PSTN call
4. the callee joins the LiveKit room as a SIP participant

## Agent Placement

The agent does not need to run on the same VPS.

Per LiveKit's self-hosted deployment model, agent servers register to LiveKit over an outbound WebSocket connection and do not need public inbound ports. That means you can:

- run the agent on this same VPS
- run the agent on another VPS
- run the agent on Railway

What should stay on the VPS is the media and SIP side:

- `livekit-server`
- `livekit-sip`

Those services need direct control of TCP and UDP ports and are not a good fit for Railway.

## Deploy Agent To The VPS

This repo now includes a separate agent compose file and a one-command deploy script:

- [docker-compose.agent.yml](/Users/caolixiang/code/grok/deploy/self-hosted/docker-compose.agent.yml)
- [.env.vps.example](/Users/caolixiang/code/grok/deploy/self-hosted/.env.vps.example)
- [deploy-agent-vps.sh](/Users/caolixiang/code/grok/deploy/self-hosted/deploy-agent-vps.sh)

The deploy script reads `.env.vps` from your local repo root and syncs it to the VPS together with the code:

```bash
cp deploy/self-hosted/.env.vps.example .env.vps
```

The deploy script also reads optional local-only SSH target settings from `.deploy.local`:

```bash
cp .deploy.local.example .deploy.local
```

Fill it with:

- `LIVEKIT_URL=ws://127.0.0.1:7880` if the agent runs on the same VPS as `livekit-server`
- `LIVEKIT_URL=ws://203.0.113.10:7880` if the agent runs elsewhere
- `LIVEKIT_API_KEY=devkey`
- `LIVEKIT_API_SECRET=<your self-hosted secret>`
- `XAI_API_KEY=<your xAI key>`
- `XAI_VOICE=Ara`
- `LIVEKIT_CLOUD_NOISE_CANCELLATION=false`

After that, every later code or prompt change can be published from your local machine with one command:

```bash
./deploy/self-hosted/deploy-agent-vps.sh
```

The script:

1. syncs the repo to `/home/ubuntu/grok-agent`
2. syncs `.env.vps` to the VPS
3. rebuilds the agent image
4. restarts the `grok-agent` container

Useful follow-up commands on the VPS:

```bash
cd /home/ubuntu/grok-agent
docker compose -f deploy/self-hosted/docker-compose.agent.yml logs -f agent
docker compose -f deploy/self-hosted/docker-compose.agent.yml ps
```

## Railway Guidance

Railway is fine for the agent container if the service stays awake and can make outbound connections to:

- your self-hosted LiveKit URL
- xAI APIs

Railway is not the right place for `livekit-server` or `livekit-sip` because the self-hosted LiveKit transport and SIP stack need direct public port exposure, including large UDP ranges.

## UI

There is no UI configured in this repo right now.

This project currently contains:

- the Python agent
- self-hosted infra config
- no web frontend
- no admin dashboard for SIP or business operations

## Twilio Alternative

If you still need `Twilio -> LiveKit SIP` for a quick inbound-only path, the legacy files are still here:

- [twiml-bin.livekit.example.xml](/Users/caolixiang/code/grok/deploy/self-hosted/twiml-bin.livekit.example.xml)
- [inbound-trunk.any-number.example.json](/Users/caolixiang/code/grok/deploy/self-hosted/inbound-trunk.any-number.example.json)
