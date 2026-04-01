import pylsl
import time


# TODO: These indexes are pulled from the drone team's data collection. Since I haven't gotten to test the Muse yet
# I don't think these indexes will pull the correct values from the Muse like they did with the emotive.
# Once we start working with BlueMuse, we will have a better understanding of how the data is collected, and therefore
# how to get it and display it. 
ThetaI = 0 #4-8 hz
AlphaI = 1 #8-13 hz
BetaI = 2 #13-30 hz
DeltaI = 3
BetaI = 4

def find_stream(stream_type="EEG", timeout=10):
	print(f"Searching for {stream_type} signals...")
	streams = pylsl.resolve_streams(wait_time=timeout)
	EEG_filtered = []
	for s in streams:
		if s.type() == stream_type:
			filtered.append(s)
	streams = EEG_filtered
	if not streams:
		raise RuntimeError(f"No {stream_type} signals found")
	return pylsl.StreamInlet(streams[0])

def get_bands(bands):
	#return the theta, alpha, beta bands
	theta = bands[ThetaI]
	alpha = bands[AlphaI]
	beta = bands[BetaI]
	return theta, alpha, beta

def engagement_formula(theta, alpha, beta):
	engagement = beta / (alpha + theta + 0.0001)
	return engagement

def main():
	inlet = find_stream("EEG")
	print ("Found stream, displaying EEG signals: \n")

	while True:
		sample, timestamp = inlet.pull_sample()
		theta, alpha, beta = get_bands(sample)
		engagement = engagement_formula(theta, alpha, beta)

		print(f"Timestamp: {timestamp:.3f}")
		print(f"theta: {theta:.3f}")
		print(f"alpha: {alpha:.3f}")
		print(f"beta: {beta:.3f}")
		print(f"engagement: {engagement:.3f}")
		print("---------------------")

if __name__ == "__main__":
	main()
