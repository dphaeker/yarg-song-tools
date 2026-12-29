// Render a MIDI file to audio with macOS's built-in General MIDI synth (offline, faster than real time).
// usage: render_midi in.mid out.caf seconds
import AVFoundation
import AudioToolbox

let args = CommandLine.arguments
guard args.count == 4, let seconds = Double(args[3]) else {
    print("usage: render_midi in.mid out.caf seconds"); exit(1)
}
let engine = AVAudioEngine()
let desc = AudioComponentDescription(componentType: kAudioUnitType_MusicDevice,
                                     componentSubType: kAudioUnitSubType_DLSSynth,
                                     componentManufacturer: kAudioUnitManufacturer_Apple,
                                     componentFlags: 0, componentFlagsMask: 0)
let synth = AVAudioUnitMIDIInstrument(audioComponentDescription: desc)
engine.attach(synth)
let reverb = AVAudioUnitReverb()
reverb.loadFactoryPreset(.mediumRoom)
reverb.wetDryMix = 12
engine.attach(reverb)
let format = AVAudioFormat(standardFormatWithSampleRate: 44100, channels: 2)!
engine.connect(synth, to: reverb, format: format)
engine.connect(reverb, to: engine.mainMixerNode, format: format)
try engine.enableManualRenderingMode(.offline, format: format, maximumFrameCount: 4096)

let seq = AVAudioSequencer(audioEngine: engine)
try seq.load(from: URL(fileURLWithPath: args[1]), options: [])
for t in seq.tracks { t.destinationAudioUnit = synth }
try engine.start()
seq.prepareToPlay()
try seq.start()

let out = try AVAudioFile(forWriting: URL(fileURLWithPath: args[2]), settings: format.settings)
let buf = AVAudioPCMBuffer(pcmFormat: engine.manualRenderingFormat, frameCapacity: 4096)!
let total = AVAudioFramePosition(seconds * 44100)
while engine.manualRenderingSampleTime < total {
    let n = AVAudioFrameCount(min(Int64(4096), total - engine.manualRenderingSampleTime))
    let status = try engine.renderOffline(n, to: buf)
    if status == .success { try out.write(from: buf) } else if status == .error { print("render error"); exit(2) }
}
seq.stop(); engine.stop()
print("rendered \(seconds)s")
