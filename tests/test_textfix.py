

def test_split_joined_words_handles_several_glued_words():
    from pdf2md.textfix import split_joined_words

    vocab = {"held", "in", "revaluation", "reserve", "within", "equity", "so", "it", "should", "be",
             "reclassified", "area"}
    s = '<text x="1">heldina revaluationreservewithinequity</text> soit shouldbereclassified area'
    assert split_joined_words(s, vocab) == ('<text x="1">held in a revaluation reserve within equity</text> '
                                            'so it should be reclassified area')
