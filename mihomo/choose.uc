#!/usr/bin/ucode
import { popen } from 'fs';
import { cursor } from 'uci';

// The profile limits names to the two providers' regional formats.
function multiplier(name) {
	let m = match(name, /-([0-9.]+)x/i) || match(name, /[|]\s*x([0-9.]+)$/i);
	return m ? +m[1] : 1;
}

const primary = getenv('NET_PRIMARY') || 'A-Primary';
let preferred = {};

function choose(delays, current, cap) {
	let tiers = [[], [], []];
	for (let name, ms in delays) {
		let rate = multiplier(name);
		if (ms > 0 && ms < 65535 && rate > 0 && rate <= cap)
			push(tiers[rate <= 2 ? 0 : rate <= 5 ? 1 : 2],
				{ name, ms, rate, primary: !!preferred[name] });
	}
	for (let tier in tiers)
		sort(tier, (a, b) => a.ms - b.ms);
	let pool = length(tiers[0]) ? tiers[0] : length(tiers[1]) ? tiers[1] : tiers[2];
	if (!length(pool))
		return null;
	let limit = pool[0].ms + 80;
	if (length(tiers[0]) && pool[0].ms > 350 && length(tiers[1]) && tiers[1][0].ms + 80 <= pool[0].ms) {
		limit = min(tiers[1][0].ms + 80, pool[0].ms - 80);
		pool = tiers[1];
	}
	let best = pool[0];
	for (let item in pool) {
		if (item.ms > limit)
			break;
		if (item.rate < best.rate || (item.rate == best.rate &&
			(item.primary != best.primary ? item.primary : item.name == current)))
			best = item;
	}
	return best;
}

const host = ARGV[0] == '--test' ? '127.0.0.1:19090' : cursor().get('nikki', 'mixin', 'api_listen');

function api(path, node) {
	let cmd = "printf 'Authorization: Bearer %s\\n' \"$(uci -q get nikki.mixin.api_secret)\" | curl -sS --max-time 60 --noproxy '*' -H @- ";
	if (node)
		cmd += "-X PUT -H 'Content-Type: application/json' -f --data '" +
			replace(sprintf('%J', { name: node }), "'", "'\\''") + "' ";
	let fd = popen(cmd + "'http://" + host + "/" + path + "'");
	let body = fd.read('all');
	if (fd.close() != 0)
		die('Nikki API failed: ' + path);
	if (!node)
		return json(body);
}

function measure(group, gpt) {
	let target = gpt ? 'https://chatgpt.com/robots.txt' : 'https://www.gstatic.com/generate_204';
	let delays = api('group/' + group + '-Auto/delay?timeout=4500&url=' + target + '&expected=' + (gpt ? 200 : 204));
	if (delays.message == 'get delay: all proxies timeout')
		return {};
	if (delays.message)
		die(delays.message);

	// A completed HEAD can have a delay even when its HTTP status was wrong.
	let providers = api('providers/proxies').providers;
	let valid = {};
	for (let id, provider in providers) {
		if (provider.vehicleType == 'Compatible')
			continue;
		for (let node in provider.proxies) {
			if (id == primary)
				preferred[node.name] = true;
			if (delays[node.name] && node.extra?.[target]?.alive)
				valid[node.name] = delays[node.name];
		}
	}
	return valid;
}

function apply_choice(region, delays, cap) {
	let group = region + '-Auto';
	let current = api('proxies/' + group).now;
	let best = choose(delays, current, cap);
	if (!best) {
		warn(group + ': no reachable candidate\n');
		return;
	}
	if (best.name != current)
		api('proxies/' + group, best.name);
	printf('%s %s %dms %gx\n', group, best.name, best.ms, best.rate);
}

let failed = false;
for (let region in ['GPT', 'JP', 'US', 'Overseas']) {
	try {
		// Probe the <=5x Japanese pool first. Only GPT can expand to 18x.
		let gpt = region == 'GPT';
		let delays = measure(gpt ? 'JP' : region, gpt);
		if (gpt && !choose(delays, null, 5))
			delays = measure('GPT', true);
		apply_choice(region, delays, gpt ? 18 : 5);
	} catch (e) {
		failed = true;
		warn(region + ': ' + e.message + '\n');
	}
}
exit(failed ? 1 : 0);
